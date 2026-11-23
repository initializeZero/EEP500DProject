"""FR-5: follow-up policies. All see the same `PolicyContext` and return a `Decision`.

- RuleBasedPolicy: the proposal's baseline — always explain (the workflow then
  gives a reinforcement question).
- HistoryRulePolicy: strong non-agentic baseline — a state machine over prior
  follow-ups and the right/wrong record; no model call, no reading of text.
- AgentPolicy: one LLM call that picks from the fixed Action set; any invalid
  output falls back to the baseline.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

from . import prompts
from .llm import BaseLLM, LLMError
from .models import OPTION_LETTERS, Action, Attempt, Decision, MaterialChunk, Question
from .state import rule_weak_topics
from .text import same_concept, terms  # noqa: F401  (terms re-exported for the harness)

VALID_ACTIONS = {a.value for a in Action}


@dataclass(frozen=True)
class PolicyContext:
    question: Question
    attempt: Attempt                         # the incorrect attempt that triggered this
    topic_history: tuple[Attempt, ...]       # all attempts on this topic, oldest first (includes `attempt`)
    prior_actions: tuple[str, ...]           # follow-up actions already taken on this topic
    retrieved: tuple[MaterialChunk, ...]     # lecture excerpts for the topic/question
    session_record: dict[str, list[bool]] = field(default_factory=dict)  # right/wrong per attempted topic (all topics)
    option_evidence: tuple[MaterialChunk, ...] = ()   # lecture excerpts closest to the CHOSEN (wrong) option
    misconceptions: tuple[dict, ...] = ()            # learner model so far (suspected / confirmed / resolved)


class RuleBasedPolicy:
    name = "rule"

    def decide(self, ctx: PolicyContext) -> Decision:
        return Decision(action=Action.EXPLAIN.value, topic=ctx.question.topic,
                        source_chunk_ids=[c.chunk_id for c in ctx.retrieved][:3] or list(ctx.question.source_chunk_ids),
                        reason="Baseline: after an incorrect answer, explain the topic, then give a reinforcement question.",
                        policy=self.name, weak_topics=rule_weak_topics(_record(ctx)))


class HistoryRulePolicy:
    """Strong non-agentic baseline: a fixed state machine over counts the app already stores.

    It sees exactly what the Agent sees, minus any reading of language: which follow-ups were already
    given on this topic and the right/wrong sequence. It cannot tell *what* the chosen distractor means,
    so "specific confusion" is the one situation it cannot recognise. Precedence (first match wins):

      1. explanation and diagnosis already given on this topic     → reinforce
      2. explanation already given and the previous answer missed  → diagnose
      3. every earlier answer on this topic was right (a slip)     → reinforce
      4. otherwise (first miss, cross-topic, anything unseen)      → explain
    """
    name = "history"

    def decide(self, ctx: PolicyContext) -> Decision:
        action, why = count_rule(ctx) or slip_or_first(ctx)
        return Decision(action=action.value, topic=ctx.question.topic, source_chunk_ids=_own_sources(ctx),
                        reason=f"History rule: {why}.", policy=self.name, weak_topics=history_weak_topics(_record(ctx)))


def _earlier(ctx: PolicyContext) -> list[bool]:
    return [a.is_correct for a in ctx.topic_history[:-1]]   # topic_history ends with the current attempt


def count_rule(ctx: PolicyContext) -> tuple[Action, str] | None:
    """Steps decided by the follow-up history alone (exact, free). None = the history does not decide."""
    prior, earlier = list(ctx.prior_actions), _earlier(ctx)
    if "explain" in prior and "diagnose" in prior:
        return Action.REINFORCE, "explanation and diagnosis already given; practise again"
    if prior and prior[-1] == "explain" and earlier and not earlier[-1]:
        return Action.DIAGNOSE, "missed again right after an explanation; check the basics"
    return None


def slip_or_first(ctx: PolicyContext) -> tuple[Action, str]:
    if (e := _earlier(ctx)) and all(e):
        return Action.REINFORCE, "earlier answers on this topic were right; likely a slip"
    return Action.EXPLAIN, "first miss on this topic; explain it"


def _own_sources(ctx: PolicyContext) -> list[str]:
    """The missed question's own sources (on topic by construction); retrieval only if it has none."""
    return list(ctx.question.source_chunk_ids)[:3] or [c.chunk_id for c in ctx.retrieved][:3]


def history_weak_topics(record: dict[str, list[bool]]) -> list[str]:
    """Weak = the latest answer on the topic is wrong, or most of its answers are wrong."""
    return [t for t, r in record.items() if r and (not r[-1] or sum(r) < len(r) / 2)]


def _record(ctx: PolicyContext) -> dict[str, list[bool]]:
    rec = {t: list(r) for t, r in ctx.session_record.items()}
    if not rec:  # older callers: fall back to this topic's history
        rec = {ctx.question.topic: [a.is_correct for a in ctx.topic_history]}
    return rec


def _history_text(ctx: PolicyContext) -> str:
    lines = []
    for i, a in enumerate(ctx.topic_history, start=1):
        current = " ← THIS ANSWER (just now)" if a is ctx.attempt or a.question_id == ctx.attempt.question_id else ""
        lines.append(f"  {i}. [{a.purpose}] chose {a.selected_option}, key {a.correct_option} → "
                     f"{'right' if a.is_correct else 'WRONG'}{current}")
    right = sum(a.is_correct for a in ctx.topic_history)
    return "\n".join(lines + [f"  ({right} right, {len(ctx.topic_history) - right} wrong on this topic so far)"])


def _record_text(ctx: PolicyContext) -> str:
    return "\n".join(f"  - {t}: " + " ".join("✓" if ok else "✗" for ok in res) for t, res in _record(ctx).items())


def agent_user_message(ctx: PolicyContext) -> str:
    q = ctx.question
    opts = "\n".join(f"{L}. {prompts.item(o)}" for L, o in zip(OPTION_LETTERS, q.options))
    return (f"Topic: {q.topic}\nQuestion ({q.purpose}): {prompts.item(q.prompt)}\n{opts}\n"
            f"Student chose: {ctx.attempt.selected_option}; correct: {q.correct_option}\n\n"
            f"Answer history on this topic (oldest first):\n{_history_text(ctx)}\n\n"
            f"Whole session so far (✓ right, ✗ wrong, oldest first):\n{_record_text(ctx)}\n\n"
            f"Follow-up actions already taken on this topic: {list(ctx.prior_actions) or 'none'}\n\n"
            f"{prompts.format_chunks(list(ctx.retrieved), max_chars=900)}")


class AgentPolicy:
    name = "agent"

    def __init__(self, llm: BaseLLM, fallback: RuleBasedPolicy | None = None):
        self.llm = llm
        self.fallback = fallback or RuleBasedPolicy()

    def validate(self, data: dict, ctx: PolicyContext) -> Decision:
        action = str(data.get("action", "")).strip().lower()
        if action not in VALID_ACTIONS:
            raise ValueError(f"unsupported action {action!r}")
        allowed = {c.chunk_id for c in ctx.retrieved} | set(ctx.question.source_chunk_ids)
        ids = data.get("source_chunk_ids") or []
        if not isinstance(ids, list):
            raise ValueError("source_chunk_ids must be a list")
        bad = [i for i in ids if i not in allowed]
        if bad:
            raise ValueError(f"cited chunk ids not in the provided material: {bad}")
        reason = str(data.get("reason", "")).strip()[:300]
        weak = data.get("weak_topics") or []
        if not isinstance(weak, list):
            raise ValueError("weak_topics must be a list")
        known = set(_record(ctx))
        weak = [t for t in dict.fromkeys(str(w).strip() for w in weak) if t in known]   # only attempted topics
        # topic is pinned to the current question's topic — the agent cannot retarget it
        return Decision(action=action, topic=ctx.question.topic, source_chunk_ids=ids, reason=reason, policy=self.name,
                        weak_topics=weak)

    def decide(self, ctx: PolicyContext) -> Decision:
        calls0, t0 = self.llm.meter.calls, time.time()
        try:
            data = self.llm.json_call(prompts.AGENT_SYSTEM, agent_user_message(ctx), purpose="agent_decision")
            d = self.validate(data, ctx)
        except (LLMError, ValueError, TypeError, json.JSONDecodeError) as e:
            d = self.fallback.decide(ctx)
            d.policy = "agent→fallback"
            d.reason = f"Agent output rejected ({e}); used baseline."
        d.model_calls = self.llm.meter.calls - calls0
        d.latency_s = round(time.time() - t0, 3)
        return d


# ----------------------------------------------------------------------------- hybrid agent
class MisconceptionCache:
    """Judgements about a (question, chosen option) pair. They depend on the question, not on the student, so one
    verified judgement (and its probe question) serves every later student who picks the same option."""

    def __init__(self):
        self.store: dict[tuple[str, str], dict] = {}
        self.hits = 0
        self.misses = 0

    def get(self, question_id: str, option: str) -> dict | None:
        hit = self.store.get((question_id, option))
        if hit is None:
            self.misses += 1
        else:
            self.hits += 1
        return hit

    def put(self, question_id: str, option: str, value: dict):
        self.store[(question_id, option)] = value


class HybridAgentPolicy:
    """The Agent as designed for this problem: code does the counting, the model does the reading.

    0. Observe (code, 0 calls): the missed question was the agent's own probe and the student picked its trap
       → the suspected confusion is CONFIRMED → contrastive explanation.
    1. Count (code, 0 calls): explanation + diagnosis done → reinforce; missed right after an explanation → diagnose.
    2. Propose (1 small call, question and options only): is the chosen option right for a related concept?
       (substitution and swap tests)
    3. Verify + probe (1 call, only if a confusion is proposed; sees only the 2-3 relevant slides): an independent
       check of the claim, and in the same reply the contrast question with its trap option.
    4. Remember (code): a confusion already in the learner model is RECURRING → explain the difference now.
       A verified (question, option) judgement is cached for every later student.
    5. Act: verified → diagnose with the probe; otherwise slip → reinforce, first miss → explain.
    Any model failure falls back to the history rule.

    Ablation switches (for the evaluation): count, verify, probe, memory; cache = a shared MisconceptionCache or None.
    """
    name = "hybrid"

    def __init__(self, llm: BaseLLM, verify: bool = True, count: bool = True, probe: bool = True, memory: bool = True,
                 cache: MisconceptionCache | None = None, name: str = "hybrid"):
        self.llm, self.use_verifier, self.use_count, self.use_probe = llm, verify, count, probe
        self.use_memory, self.cache, self.name = memory, cache, name

    def decide(self, ctx: PolicyContext) -> Decision:
        q, calls0, t0 = ctx.question, self.llm.meter.calls, time.time()
        base = dict(topic=q.topic, source_chunk_ids=_own_sources(ctx), policy=self.name,
                    weak_topics=history_weak_topics(_record(ctx)))
        ruled = count_rule(ctx) if self.use_count else None
        if self.use_memory and q.probes and q.trap_option and ctx.attempt.selected_option == q.trap_option:
            d = Decision(action=Action.EXPLAIN.value, decided_by="hypothesis confirmed", confused_with=q.probes,
                         reason=(f"You picked the “{q.probes}” answer again on a question built to separate the two: "
                                 f"the confusion is confirmed. Explain how they differ."), **base)
        elif ruled:
            d = Decision(action=ruled[0].value, reason=f"History decides: {ruled[1]}.", decided_by="rule", **base)
        else:
            d = self._read(ctx, base)
            if self.use_memory and d.confused_with and d.action == Action.DIAGNOSE.value:
                seen = next((m for m in ctx.misconceptions if m.get("topic") == q.topic
                             and m.get("status") in ("suspected", "confirmed") and same_concept(m["confused_with"], d.confused_with)), None)
                if seen:   # already suspected or confirmed: do not test again, teach the difference
                    d.action, d.decided_by, d.prepared_question = Action.EXPLAIN.value, "recurring", None
                    d.reason = (f"The same confusion with “{d.confused_with}” has appeared before "
                                f"({seen['status']}, seen {seen['times_seen']}×): explain the difference now.")
        if not self.use_probe and d.action == Action.DIAGNOSE.value:   # ablation: diagnose without the designed probe
            d.prepared_question, d.confused_with = None, ""
        d.model_calls = self.llm.meter.calls - calls0
        d.latency_s = round(time.time() - t0, 3)
        return d

    def material(self, ctx: PolicyContext, limit: int = 8) -> list[MaterialChunk]:
        seen, out = set(), []
        own = [c for c in ctx.retrieved if c.chunk_id in set(ctx.question.source_chunk_ids)]
        order = [*own, *ctx.option_evidence, *ctx.retrieved]
        for c in order:
            if c.chunk_id not in seen:
                seen.add(c.chunk_id)
                out.append(c)
        return out[:limit]

    def _judge(self, ctx: PolicyContext) -> dict:
        """Propose (+ verify, + probe). Returns {"verdict", "concept", "ids", "verified", "reason", "question"}."""
        q = ctx.question
        chosen = q.options[OPTION_LETTERS.index(ctx.attempt.selected_option)]
        correct = q.options[OPTION_LETTERS.index(q.correct_option)]
        user = prompts.misconception_user(q.topic, q.prompt, q.options, q.correct_option, ctx.attempt.selected_option)
        data = self.llm.json_call(prompts.MISCONCEPTION_SYSTEM, user, purpose="misconception_check")
        verdict = str(data.get("verdict", "")).strip().lower()
        concept = str(data.get("confused_with", "")).strip()[:120]
        out = {"verdict": verdict, "concept": concept, "ids": [], "verified": False, "reason": "", "question": None}
        if verdict != "confusion" or not concept:
            return out
        if not self.use_verifier:
            out["verified"] = True
            return out
        # verify and write the probe in one call, seeing only the slides that matter
        chunks = self.material(ctx, limit=3)
        check = self.llm.json_call(prompts.VERIFY_AND_PROBE_SYSTEM,
                                   prompts.verify_probe_user(q.topic, q.prompt, correct, chosen, concept, chunks),
                                   purpose="verify_and_probe")
        out["verified"] = check.get("supported") is True and check.get("covered") is not False
        out["reason"] = str(check.get("reason", ""))[:160]
        if check.get("covered") is False:   # the slides do not teach the asked concept: never build a probe on it
            out["reason"] = "the lecture material does not cover the concept asked"
        qd = check.get("question")
        if out["verified"] and isinstance(qd, dict):
            out["question"] = qd
            out["ids"] = [i for i in qd.get("source_chunk_ids", []) if i in {c.chunk_id for c in chunks}]
        return out

    def _read(self, ctx: PolicyContext, base: dict) -> Decision:
        q = ctx.question
        fallback, why = slip_or_first(ctx)
        hit = self.cache.get(q.question_id, ctx.attempt.selected_option) if self.cache is not None else None
        try:
            j = hit if hit is not None else self._judge(ctx)
        except (LLMError, ValueError, TypeError, AttributeError, json.JSONDecodeError) as e:
            d = Decision(action=fallback.value, reason=f"Model unavailable ({e}); history rule: {why}.",
                         decided_by="fallback", **base)
            d.policy = f"{self.name}→fallback"
            return d
        if self.cache is not None and hit is None:
            self.cache.put(q.question_id, ctx.attempt.selected_option, j)
        cached = {"cache_hit": hit is not None}
        if j["verdict"] != "confusion" or not j["concept"]:
            return Decision(action=fallback.value, decided_by="model",
                            reason=f"No specific confusion in the chosen option; {why}.", **base, **cached)
        if not j["verified"]:
            return Decision(action=fallback.value, decided_by="model (claim rejected)",
                            reason=f"Proposed confusion with “{j['concept']}” failed the independent check ({j['reason']}); {why}.",
                            **base, **cached)
        where = f" (lecture: {', '.join(j['ids'])})" if j["ids"] else ""
        return Decision(action=Action.DIAGNOSE.value, decided_by="model", confused_with=j["concept"],
                        evidence_chunk_ids=list(j["ids"]), prepared_question=j.get("question"),
                        reason=(f"The chosen option is the right answer for “{j['concept']}”, not for what was asked{where}; "
                                f"diagnose with a question that separates the two."),
                        **{**base, "source_chunk_ids": list(dict.fromkeys([*base["source_chunk_ids"], *j["ids"]]))},
                        **cached)


class LLMTutorPolicy:
    """Pure-LLM baseline: one large call per wrong answer decides AND writes the whole follow-up (explanation and
    next question), with the history, the session record and the slides in the prompt. No counting in code, no
    verification, no learner model, no cache."""
    name = "llm_tutor"

    def __init__(self, llm: BaseLLM):
        self.llm = llm

    def decide(self, ctx: PolicyContext) -> Decision:
        calls0, t0 = self.llm.meter.calls, time.time()
        base = dict(topic=ctx.question.topic, policy=self.name)
        try:
            data = self.llm.json_call(prompts.LLM_TUTOR_SYSTEM, agent_user_message(ctx), purpose="llm_tutor")
            action = str(data.get("action", "")).strip().lower()
            if action not in VALID_ACTIONS:
                raise ValueError(f"unsupported action {action!r}")
            shown = {c.chunk_id for c in ctx.retrieved} | set(ctx.question.source_chunk_ids)
            expl = None
            if action == Action.EXPLAIN.value:
                ids = [i for i in (data.get("explanation_chunk_ids") or []) if i in shown]
                expl = {"explanation": str(data.get("explanation") or ""), "source_chunk_ids": ids,
                        "supported": bool(data.get("explanation_supported", True)) and bool(ids)}
            known = set(_record(ctx))
            d = Decision(action=action, source_chunk_ids=_own_sources(ctx), reason=str(data.get("reason", ""))[:300],
                         weak_topics=[t for t in (data.get("weak_topics") or []) if t in known],
                         prepared_question=data.get("question") if isinstance(data.get("question"), dict) else None,
                         prepared_explanation=expl, **base)
        except (LLMError, ValueError, TypeError, AttributeError, json.JSONDecodeError) as e:
            action, why = count_rule(ctx) or slip_or_first(ctx)
            d = Decision(action=action.value, source_chunk_ids=_own_sources(ctx), reason=f"LLM tutor failed ({e}); {why}.",
                         weak_topics=history_weak_topics(_record(ctx)), **base)
            d.policy = f"{self.name}→fallback"
        d.model_calls = self.llm.meter.calls - calls0
        d.latency_s = round(time.time() - t0, 3)
        return d
