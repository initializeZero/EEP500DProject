"""End-to-end smoke test: one real PDF → a full practice session (Agent) → the Agent Lab's three-way replay.

    python scripts/smoke_session_replay.py "test_slide_docs/2026-4 Object Detection and Tracking.pdf"

Follows the same backend path as the app's upload + "Start practice" (parse → topics → questions → answers).
The student answers the first two initial questions wrongly (the first by picking a distractor, chosen by
the model as the most tempting), the rest correctly, and follows every follow-up. Then it replays the
session's wrong answers through the rule-based baseline, a pure LLM and the Agent, prints the comparison
and writes the CSV to data/smoke/session_three_ways.csv (gitignored). Needs OPENAI_API_KEY.
"""
from __future__ import annotations

import csv
import pickle
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from coursepilot.generation import extract_topics  # noqa: E402
from coursepilot.llm import OpenAILLM  # noqa: E402
from coursepilot.parsing import parse_files  # noqa: E402
from coursepilot.policy import HybridAgentPolicy, LLMTutorPolicy, RuleBasedPolicy  # noqa: E402
from coursepilot.replay import replay_session  # noqa: E402
from coursepilot.retrieval import RetrievalIndex  # noqa: E402
from coursepilot.workflow import QuizController  # noqa: E402


def main(pdf: str):
    rep = parse_files([ROOT / pdf])
    print(f"parsed {len(rep.chunks)} chunks from {Path(pdf).name}")
    llm = OpenAILLM()
    index = RetrievalIndex(rep.chunks)
    topics = extract_topics(rep.chunks, llm)
    print(f"{len(topics)} topics: {list(topics)[:6]}")
    ctl = QuizController(index, topics, llm, HybridAgentPolicy(llm), n_initial=5)
    ctl.start()
    initial_wrong = 2
    snapshots = {}
    while not ctl.finished and len(ctl.state.attempts) < 14:
        q = ctl.current()
        n_initial_done = sum(a_.purpose == "initial" for a_ in ctl.state.attempts)
        wrong = q.purpose == "initial" and n_initial_done < initial_wrong
        if q.trap_option:                       # a probe: the student falls for the trap (holds the confusion)
            choice = q.trap_option
        elif wrong:
            choice = next(L for L in "ABCD" if L != q.correct_option)
        else:
            choice = q.correct_option
        fb = ctl.answer(choice)
        snapshots[q.question_id] = fb
        d = fb.decision
        print(f"  {len(ctl.state.attempts):2d}. [{q.purpose}] {q.topic[:40]:40s} chose {choice} "
              f"{'✓' if fb.attempt.is_correct else '✗'}" + (f" → {d.action} ({d.decided_by})" if d else ""))
    s = ctl.summary()
    print(f"session: {s['questions_answered']} answers, {s['correct']} right, {s['model_calls']} model calls, "
          f"{index.searches} searches, {llm.meter.tokens_in + llm.meter.tokens_out:,} tokens; "
          f"misconceptions: {[(m['confused_with'], m['status']) for m in s['misconceptions']]}")
    out = ROOT / "data" / "smoke"
    out.mkdir(parents=True, exist_ok=True)
    with (out / "session.pkl").open("wb") as f:   # lets the Agent Lab check reuse this exact session
        pickle.dump({"chunks": rep.chunks, "topics": topics, "state": ctl.state, "snapshots": snapshots}, f)
    rows = replay_session(ctl, {"rule": lambda m: RuleBasedPolicy(), "llm_tutor": LLMTutorPolicy,
                                "hybrid": HybridAgentPolicy}, lambda: OpenAILLM())
    with (out / "session_three_ways.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print("\nreplay of the session's wrong answers (per wrong answer, mean):")
    for name in ("rule", "llm_tutor", "hybrid"):
        rs = [r for r in rows if r["strategy"] == name]
        mean = lambda k: sum(r[k] for r in rs) / len(rs)   # noqa: E731
        print(f"  {name:10s} calls {mean('model_calls'):.2f}  searches {mean('searches'):.1f}  tokens {mean('tokens'):,.0f}  "
              f"seconds {mean('seconds'):.1f}  actions {[r['action'] for r in rs]}  errors {[r['error'] for r in rs if r['error']]}")
    print(f"CSV: {out / 'session_three_ways.csv'}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "test_slide_docs/2026-4 Object Detection and Tracking.pdf")
