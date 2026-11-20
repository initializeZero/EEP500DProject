"""Replay a finished practice session through several follow-up strategies, from the same states.

The Agent Lab uses this to compare, on the student's OWN session, what each strategy would have done after
every wrong answer and what it would have cost: model calls, retrieval searches, tokens and seconds.

For every wrong answer i of the session, each strategy gets a fresh controller whose state holds the
session's questions, the answers before i and the follow-ups recorded before i; it then processes answer i
exactly as the app would (decision + explanation + next question). The learner model starts empty in a replay.
"""
from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from .llm import BaseLLM
from .retrieval import MeteredIndex
from .state import SessionState
from .workflow import QuizController


def wrong_answers(ctl) -> list[int]:
    """Indices (into the session's attempts) of all wrong answers (some may hit the follow-up cap in the replay)."""
    return [i for i, a in enumerate(ctl.state.attempts) if not a.is_correct]


def state_before(ctl, i: int) -> SessionState:
    st = SessionState()
    for q in ctl.state.questions.values():
        st.add_question(q)
    before = ctl.state.attempts[:i]
    for a in before:
        st.record_attempt(a)
    seen = {a.question_id for a in before}
    for rec in ctl.state.activities:   # follow-ups that were triggered by an earlier answer
        if rec.after_question_id in seen:
            st.record_activity(rec)
    return st


def replay_one(ctl, i: int, strategy: str, make_policy: Callable[[BaseLLM], object], make_llm: Callable[[], BaseLLM]) -> dict:
    a = ctl.state.attempts[i]
    q = ctl.state.questions[a.question_id]
    llm, index = make_llm(), MeteredIndex(ctl.index)
    row = {"event": i + 1, "question_id": q.question_id, "topic": q.topic, "question": q.prompt[:140],
           "chosen": a.selected_option, "correct": q.correct_option, "strategy": strategy, "action": "",
           "decided_by": "", "confused_with": "", "next_question": "", "explanation": False, "probe": False,
           "decision_calls": 0, "followup_text": "",
           "model_calls": 0, "searches": 0, "tokens_in": 0, "tokens_out": 0, "tokens": 0, "seconds": 0.0,
           "tokens_by_purpose": "{}", "error": ""}
    try:
        c2 = QuizController(index, ctl.topics, llm, make_policy(llm), state=state_before(ctl, i),
                            max_followups_per_topic=ctl.max_followups)
        c2.queue.append(q)
        t0 = time.time()
        fb = c2.answer(a.selected_option)
        row["seconds"] = round(time.time() - t0, 2)
        d = fb.decision
        row["action"] = d.action if d else ("follow-up limit" if fb.notes else "none")
        if d:
            row["decided_by"], row["confused_with"], row["decision_calls"] = d.decided_by, d.confused_with, d.model_calls
        nq = fb.next_question
        row["next_question"] = nq.purpose if nq else ""
        row["probe"] = bool(nq and nq.trap_option)
        row["explanation"] = fb.explanation is not None
        # what the student would see next: used to check whether the follow-up addresses a confusion
        row["followup_text"] = " ".join([(fb.explanation or {}).get("explanation", ""),
                                         (nq.prompt + " " + " ".join(nq.options)) if nq else ""])[:2000]
    except Exception as e:   # shown in the table, never raised into the UI
        row["error"] = f"{type(e).__name__}: {e}"
    m = llm.meter
    row.update(model_calls=m.calls, searches=index.searches, tokens_in=m.tokens_in, tokens_out=m.tokens_out,
               tokens=m.tokens_in + m.tokens_out, tokens_by_purpose=json.dumps(m.tokens_by_purpose))
    return row


def replay_session(ctl, strategies: dict[str, Callable[[BaseLLM], object]], make_llm: Callable[[], BaseLLM],
                   workers: int = 6, events: list[int] | None = None) -> list[dict]:
    """Replay the given wrong-answer indices (default: all of them) through every strategy."""
    todo = wrong_answers(ctl) if events is None else events
    jobs = [(i, name, factory) for i in todo for name, factory in strategies.items()]
    with ThreadPoolExecutor(max_workers=workers) as ex:
        return list(ex.map(lambda j: replay_one(ctl, j[0], j[1], j[2], make_llm), jobs))
