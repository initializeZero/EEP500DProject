"""Shared data structures (proposal Part II §5). Agree on these before changing them.

Everything is a plain dataclass so it serialises to JSON with `asdict` and loads
back with `from_dict`.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field, fields
from enum import Enum

OPTION_LETTERS = ("A", "B", "C", "D")


class Action(str, Enum):
    """The fixed follow-up action set (FR-5). The Agent may only choose from these."""
    EXPLAIN = "explain"
    DIAGNOSE = "diagnose"
    REINFORCE = "reinforce"
    REASSESS = "reassess"


class TopicStatus(str, Enum):
    """Session-only labels (FR-6) — evidence from this practice session, not a judgment of ability."""
    NOT_SEEN = "not seen"
    INSUFFICIENT = "insufficient evidence"
    NEEDS_PRACTICE = "needs practice"
    REVIEW = "review recommended"
    POSSIBLY_MASTERED = "possibly mastered"


class _Serde:
    def to_dict(self) -> dict:
        d = asdict(self)
        for k, v in d.items():
            if isinstance(v, Enum):
                d[k] = v.value
        return d

    @classmethod
    def from_dict(cls, d: dict):
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in d.items() if k in names})


@dataclass
class MaterialChunk(_Serde):
    chunk_id: str
    file_name: str
    page_or_slide: int          # 1-based page (PDF) or slide (PPTX) number
    text: str
    kind: str = "page"          # "page" | "slide"
    course_id: str | None = None

    @property
    def citation(self) -> str:
        label = "slide" if self.kind == "slide" else "p."
        return f"{self.file_name}, {label} {self.page_or_slide}"


@dataclass
class Question(_Serde):
    question_id: str
    topic: str
    prompt: str
    options: list[str]                  # exactly 4, in A-D order
    correct_option: str                 # "A".."D"
    explanation: str
    source_chunk_ids: list[str]
    purpose: str = "initial"            # initial | diagnostic | reinforcement | reassessment
    flagged: bool = False               # FR-3: weak/unverified grounding → review
    flag_reason: str = ""
    probes: str = ""                    # hypothesis this question tests: the concept the student may confuse it with
    trap_option: str = ""               # the option a student holding that confusion would choose ("" = none)


@dataclass
class Attempt(_Serde):
    question_id: str
    topic: str
    selected_option: str
    correct_option: str
    is_correct: bool
    purpose: str = "initial"
    timestamp: float = field(default_factory=time.time)


@dataclass
class TopicState(_Serde):
    topic: str
    status: str = TopicStatus.NOT_SEEN.value
    evidence_summary: str = ""
    updated_after_question_id: str | None = None


@dataclass
class Decision(_Serde):
    """Output of a follow-up policy (proposal Part II §6)."""
    action: str                         # an Action value
    topic: str
    source_chunk_ids: list[str]
    reason: str
    policy: str = "rule"                # "rule" | "agent" | "agent→fallback"
    weak_topics: list[str] = field(default_factory=list)   # advisory; never written to TopicState
    model_calls: int = 0
    latency_s: float = 0.0
    decided_by: str = ""                # hybrid: "rule" | "model" | "model (claim rejected)" | "fallback"
    confused_with: str = ""             # hybrid: the related concept the chosen option is right for (verified)
    evidence_chunk_ids: list[str] = field(default_factory=list)   # hybrid: where that was checked
    prepared_question: dict | None = None     # a follow-up question the policy already wrote (saves a generation call)
    prepared_explanation: dict | None = None  # an explanation the policy already wrote (pure-LLM tutor)
    cache_hit: bool = False                   # hybrid: the judgement came from the (question, option) cache
