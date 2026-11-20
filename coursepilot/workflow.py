"""Quiz workflow controller: initial quiz → grade → (wrong) policy → follow-up → reassess → summary.

UI-agnostic: the Streamlit app and the evaluation harness both drive this class.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from . import generation
from .grading import grade
from .llm import BaseLLM, LLMError
from .models import Action, Attempt, Decision, Question, TopicState
from .policy import PolicyContext
from .retrieval import RetrievalIndex
from .state import ActivityRecord, SessionState

ACTION_TO_PURPOSE = {Action.DIAGNOSE.value: "diagnostic", Action.REINFORCE.value: "reinforcement",
                     Action.REASSESS.value: "reassessment"}


@dataclass
class Feedback:
    question: Question
    attempt: Attempt
    topic_state: TopicState
    decision: Decision | None = None
    explanation: dict | None = None
    next_question: Question | None = None
    notes: list[str] = field(default_factory=list)
    retrieved_ids: list[str] | None = None


class QuizController:
    def __init__(self, index: RetrievalIndex, topics: dict[str, list[str]], llm: BaseLLM, policy,
                 n_initial: int = 5, max_followups_per_topic: int = 3, state: SessionState | None = None):
        self.index, self.topics, self.llm, self.policy = index, topics, llm, policy
        self.n_initial, self.max_followups = n_initial, max_followups_per_topic
        self.state = state or SessionState()
        self.queue: deque[Question] = deque()

    # ------------------------------------------------------------------ setup
    def start(self) -> list[Question]:
        made: list[Question] = []
        names = self.initial_topics()
        i = 0
        while len(made) < self.n_initial and i < self.n_initial * 2 and names:
            topic = names[i % len(names)]
            i += 1
            q = self._new_question(topic, "initial")
            if q:
                made.append(q)
        self.queue.extend(made)
        return made

    def initial_topics(self) -> list[str]:
        """With more topics than questions, cover the most substantial topics (most chunks), in course order."""
        order = list(self.topics)
        if len(order) <= self.n_initial:
            return order
        top = set(sorted(order, key=lambda t: -len(self.topics[t]))[:self.n_initial])
        return [t for t in order if t in top]

    def _new_question(self, topic: str, purpose: str, anchor: Question | None = None) -> Question | None:
        avoid = [q.prompt for q in self.state.questions.values() if q.topic == topic]
        try:
            qs = generation.generate_questions(topic, self.topics.get(topic, []), self.index, self.llm,
                                               purpose=purpose, n=1, avoid=avoid, anchor=anchor)
        except LLMError:
            return None
        if not qs:
            return None
        self.state.add_question(qs[0])
        return qs[0]

    # ------------------------------------------------------------------ loop
    def current(self) -> Question | None:
        return self.queue[0] if self.queue else None

    @property
    def finished(self) -> bool:
        return not self.queue

    def answer(self, selected_option: str) -> Feedback:
        q = self.queue.popleft()
        attempt = grade(q, selected_option)                 # deterministic, no LLM
        ts = self.state.record_attempt(attempt)
        fb = Feedback(question=q, attempt=attempt, topic_state=ts)

        if not attempt.is_correct:
            if len(self.state.topic_activities(q.topic)) >= self.max_followups:
                fb.notes.append("Follow-up limit for this topic reached; it is marked for review.")
            else:
                self._follow_up(q, attempt, fb)
        elif q.purpose in ("diagnostic", "reinforcement") and not self._asked(q.topic, "reassessment"):
            nq = self._new_question(q.topic, "reassessment", anchor=self._anchor(q))
            self._log(q, Decision(action=Action.REASSESS.value, topic=q.topic, source_chunk_ids=[],
                                  reason="Correct follow-up answer; check improvement with a new question.",
                                  policy="workflow"))
            self._enqueue(nq, fb)
        return fb

    def _anchor(self, q: Question) -> Question:
        """The question that started this follow-up chain: the most recent missed non-diagnostic one on the topic."""
        for a in reversed(self.state.attempts):
            prev = self.state.questions.get(a.question_id)
            if prev and prev.topic == q.topic and not a.is_correct and prev.purpose != "diagnostic":
                return prev
        return q

    def _asked(self, topic: str, purpose: str) -> bool:
        return any(q.topic == topic and q.purpose == purpose for q in self.state.questions.values())

    def _enqueue(self, q: Question | None, fb: Feedback):
        if q is None:
            fb.notes.append("Could not generate a supported follow-up question from the materials.")
            return
        self.queue.appendleft(q)
        fb.next_question = q

    def _context(self, q: Question, attempt: Attempt) -> PolicyContext:
        retrieved = list(self.index.get(q.source_chunk_ids))
        seen = {c.chunk_id for c in retrieved}
        for c, _ in self.index.search(f"{q.topic} {q.prompt}", k=4):
            if c.chunk_id not in seen:
                retrieved.append(c)
                seen.add(c.chunk_id)
        return PolicyContext(question=q, attempt=attempt,
                             topic_history=tuple(self.state.topic_attempts(q.topic)),
                             prior_actions=tuple(self.state.topic_activities(q.topic)),
                             retrieved=tuple(retrieved),
                             session_record=self.state.session_record())

    def _follow_up(self, q: Question, attempt: Attempt, fb: Feedback):
        context = self._context(q, attempt)
        fb.retrieved_ids = [chunk.chunk_id for chunk in context.retrieved]
        decision = self.policy.decide(context)
        fb.decision = decision
        if decision.action == Action.EXPLAIN.value:
            try:
                fb.explanation = generation.explain(q.topic, q, self.index, self.llm)
            except LLMError as e:
                fb.explanation = {"explanation": f"Explanation unavailable ({e}).", "source_chunk_ids": [],
                                  "supported": False}
            decision.source_chunk_ids = sorted(set(decision.source_chunk_ids) | set(fb.explanation["source_chunk_ids"]))
            self._log(q, decision)
            self._enqueue(self._new_question(q.topic, "reinforcement", anchor=self._anchor(q)), fb)   # explanation is followed by a check
        else:
            self._log(q, decision)
            self._enqueue(self._new_question(q.topic, ACTION_TO_PURPOSE[decision.action], anchor=self._anchor(q)), fb)

    def _log(self, q: Question, d: Decision):
        self.state.record_activity(ActivityRecord(topic=q.topic, action=d.action, policy=d.policy, reason=d.reason,
                                                  source_chunk_ids=list(d.source_chunk_ids),
                                                  after_question_id=q.question_id))

    # ------------------------------------------------------------------ summary
    def summary(self) -> dict:
        def cite(cid):
            c = self.index.by_id.get(cid)
            return c.citation if c else cid
        s = self.state.summary(citation_of=cite)
        s["model_calls"] = self.llm.meter.calls
        s["model_calls_by_purpose"] = dict(self.llm.meter.by_purpose)
        s["model_seconds"] = round(self.llm.meter.seconds, 2)
        return s
