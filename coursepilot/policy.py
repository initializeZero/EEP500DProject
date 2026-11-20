"""FR-5: follow-up policies. Both see the same `PolicyContext` and return a `Decision`.

- RuleBasedPolicy: the proposal's baseline — always explain (the workflow then
  gives a reinforcement question).
- AgentPolicy: one LLM call that picks from the fixed Action set; any invalid
  output falls back to the baseline.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field

from . import prompts
from .llm import BaseLLM, LLMError
from .models import OPTION_LETTERS, Action, Attempt, Decision, MaterialChunk, Question
from .state import rule_weak_topics

VALID_ACTIONS = {a.value for a in Action}


@dataclass(frozen=True)
class PolicyContext:
    question: Question
    attempt: Attempt                         # the incorrect attempt that triggered this
    topic_history: tuple[Attempt, ...]       # all attempts on this topic, oldest first (includes `attempt`)
    prior_actions: tuple[str, ...]           # follow-up actions already taken on this topic
    retrieved: tuple[MaterialChunk, ...]     # lecture excerpts for the topic/question
    session_record: dict[str, list[bool]] = field(default_factory=dict)  # right/wrong per attempted topic (all topics)


class RuleBasedPolicy:
    name = "rule"

    def decide(self, ctx: PolicyContext) -> Decision:
        return Decision(action=Action.EXPLAIN.value, topic=ctx.question.topic,
                        source_chunk_ids=[c.chunk_id for c in ctx.retrieved][:3] or list(ctx.question.source_chunk_ids),
                        reason="Baseline: after an incorrect answer, explain the topic, then give a reinforcement question.",
                        policy=self.name, weak_topics=rule_weak_topics(_record(ctx)))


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
    opts = "\n".join(f"{L}. {o}" for L, o in zip(OPTION_LETTERS, q.options))
    return (f"Topic: {q.topic}\nQuestion ({q.purpose}): {q.prompt}\n{opts}\n"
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
