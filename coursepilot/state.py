"""FR-6 / FR-7: answer history, temporary topic status, and the practice summary.

The history is append-only from the outside: policies get read-only views
(tuples) and cannot edit or delete attempts.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .models import Attempt, Question, TopicState, TopicStatus

REVIEW_STATUSES = {TopicStatus.NEEDS_PRACTICE.value, TopicStatus.REVIEW.value}


def status_from_results(results: list[bool]) -> tuple[str, str]:
    """Conservative rule: one answer is never enough to call a topic mastered or weak."""
    if not results:
        return TopicStatus.NOT_SEEN.value, "no answers yet"
    n, right = len(results), sum(results)
    summary = f"{right}/{n} correct this session"
    last2 = results[-2:]
    if n == 1:
        if results[0]:
            return TopicStatus.INSUFFICIENT.value, summary + " (one answer is not enough evidence)"
        return TopicStatus.REVIEW.value, summary + " (single miss — review suggested, not a firm judgment)"
    if all(last2):
        return TopicStatus.POSSIBLY_MASTERED.value, summary + "; last two correct"
    if not any(last2):
        return TopicStatus.NEEDS_PRACTICE.value, summary + "; last two incorrect"
    return TopicStatus.REVIEW.value, summary + "; mixed recent results"


def topic_status(attempts: list[Attempt]) -> tuple[str, str]:
    return status_from_results([a.is_correct for a in attempts])


def rule_weak_topics(record: dict[str, list[bool]]) -> list[str]:
    """Topics the shared status rule labels 'needs practice' or 'review recommended'."""
    return [t for t, res in record.items() if status_from_results(res)[0] in REVIEW_STATUSES]


@dataclass
class ActivityRecord:
    topic: str
    action: str
    policy: str
    reason: str
    source_chunk_ids: list[str]
    after_question_id: str


@dataclass
class SessionState:
    topics: dict[str, TopicState] = field(default_factory=dict)
    questions: dict[str, Question] = field(default_factory=dict)
    _attempts: list[Attempt] = field(default_factory=list)
    activities: list[ActivityRecord] = field(default_factory=list)
    misconceptions: list[dict] = field(default_factory=list)   # learner model: suspected/confirmed/resolved confusions

    # -- read-only views -------------------------------------------------
    @property
    def attempts(self) -> tuple[Attempt, ...]:
        return tuple(self._attempts)

    def topic_attempts(self, topic: str) -> list[Attempt]:
        return [a for a in self._attempts if a.topic == topic]

    def session_record(self) -> dict[str, list[bool]]:
        """Right/wrong sequence per attempted topic, oldest first."""
        rec: dict[str, list[bool]] = {}
        for a in self._attempts:
            rec.setdefault(a.topic, []).append(a.is_correct)
        return rec

    def topic_activities(self, topic: str) -> list[str]:
        return [r.action for r in self.activities if r.topic == topic]

    # -- writes (only the workflow controller calls these) ---------------
    def add_question(self, q: Question):
        self.questions[q.question_id] = q
        self.topics.setdefault(q.topic, TopicState(topic=q.topic))

    def record_attempt(self, attempt: Attempt) -> TopicState:
        self._attempts.append(attempt)
        status, evidence = topic_status(self.topic_attempts(attempt.topic))
        ts = self.topics.setdefault(attempt.topic, TopicState(topic=attempt.topic))
        ts.status, ts.evidence_summary, ts.updated_after_question_id = status, evidence, attempt.question_id
        return ts

    def record_activity(self, rec: ActivityRecord):
        self.activities.append(rec)

    def find_misconception(self, topic: str, confused_with: str) -> dict | None:
        from .text import same_concept
        return next((m for m in self.misconceptions
                     if m["topic"] == topic and same_concept(m["confused_with"], confused_with)), None)

    def note_misconception(self, topic: str, confused_with: str, status: str, question_id: str, event: str) -> dict:
        """Update the learner model. status: suspected | confirmed | resolved."""
        m = self.find_misconception(topic, confused_with)
        if m is None:
            m = {"topic": topic, "confused_with": confused_with, "status": status, "times_seen": 0, "history": []}
            self.misconceptions.append(m)
        if status in ("suspected", "confirmed"):
            m["times_seen"] += 1
        if not (m["status"] == "confirmed" and status == "suspected"):   # a confirmed belief is not downgraded
            m["status"] = status
        m["history"].append({"question_id": question_id, "event": event})
        return m

    # -- summary ---------------------------------------------------------
    def summary(self, citation_of=lambda cid: cid) -> dict:
        n = len(self._attempts)
        right = sum(a.is_correct for a in self._attempts)
        review = [t for t in self.topics.values() if t.status in REVIEW_STATUSES]
        sources: dict[str, set[str]] = {}
        for t in review:
            ids = {cid for q in self.questions.values() if q.topic == t.topic for cid in q.source_chunk_ids}
            ids |= {cid for r in self.activities if r.topic == t.topic for cid in r.source_chunk_ids}
            sources[t.topic] = {citation_of(c) for c in ids}
        return {
            "questions_answered": n,
            "correct": right,
            "accuracy": round(right / n, 3) if n else None,
            "topics": [t.to_dict() for t in self.topics.values()],
            "review_topics": [t.topic for t in review],
            "review_sources": {k: sorted(v) for k, v in sources.items()},
            "activities": [r.__dict__ for r in self.activities],
            "misconceptions": [dict(m) for m in self.misconceptions],
        }

    # -- export for the student -----------------------------------------
    def export_dict(self) -> dict:
        """The downloadable report: like to_dict, but only questions the student has answered. Follow-ups are
        generated (with their answer key, and a probe's trap option) before they are shown, so exporting every
        stored question mid-session would reveal the next answer."""
        d = self.to_dict()
        answered = {a.question_id for a in self._attempts}
        d["questions"] = {k: v for k, v in d["questions"].items() if k in answered}
        return d

    # -- persistence (prototype only; local JSON) ------------------------
    def to_dict(self) -> dict:
        return {"topics": {k: v.to_dict() for k, v in self.topics.items()},
                "questions": {k: v.to_dict() for k, v in self.questions.items()},
                "attempts": [a.to_dict() for a in self._attempts],
                "activities": [r.__dict__ for r in self.activities],
                "misconceptions": self.misconceptions}

    @classmethod
    def from_dict(cls, d: dict) -> "SessionState":
        s = cls(topics={k: TopicState.from_dict(v) for k, v in d.get("topics", {}).items()},
                questions={k: Question.from_dict(v) for k, v in d.get("questions", {}).items()})
        s._attempts = [Attempt.from_dict(a) for a in d.get("attempts", [])]
        s.activities = [ActivityRecord(**r) for r in d.get("activities", [])]
        s.misconceptions = list(d.get("misconceptions", []))
        return s

    def save(self, path: str | Path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_text(json.dumps(self.to_dict(), indent=2, ensure_ascii=False))
