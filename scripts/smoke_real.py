"""Live smoke test on real lecture files (needs OPENAI_API_KEY).

    python scripts/smoke_real.py test_slide_docs/2026-*.pdf

Parses the files, extracts topics, builds an initial quiz once, then replays the same
scripted student (wrong on the first two questions, right afterwards) under both
policies. Saves everything to data/smoke/ for review.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from coursepilot.generation import extract_topics  # noqa: E402
from coursepilot.llm import OpenAILLM  # noqa: E402
from coursepilot.models import OPTION_LETTERS  # noqa: E402
from coursepilot.parsing import parse_files  # noqa: E402
from coursepilot.policy import AgentPolicy, RuleBasedPolicy  # noqa: E402
from coursepilot.retrieval import RetrievalIndex  # noqa: E402
from coursepilot.state import SessionState  # noqa: E402
from coursepilot.workflow import QuizController  # noqa: E402


def wrong(q):
    return next(L for L in OPTION_LETTERS if L != q.correct_option)


def main(paths):
    out = ROOT / "data" / "smoke"
    out.mkdir(parents=True, exist_ok=True)
    rep = parse_files(paths)
    print(f"parsed {len(rep.chunks)} chunks; errors={rep.errors}")
    index = RetrievalIndex(rep.chunks)

    setup = OpenAILLM()
    t = time.time()
    topics = extract_topics(rep.chunks, setup)
    print(f"\n{len(topics)} topics ({time.time() - t:.1f}s):")
    for k, v in topics.items():
        print(f"  - {k}: {len(v)} chunks, e.g. {v[:4]}")

    t = time.time()
    base = QuizController(index, topics, setup, RuleBasedPolicy(), n_initial=5)
    initial = base.start()
    print(f"\ninitial quiz: {len(initial)} questions ({time.time() - t:.1f}s)")
    for q in initial:
        flag = f"  [FLAGGED: {q.flag_reason}]" if q.flagged else ""
        print(f"  [{q.topic}] {q.prompt}\n     key={q.correct_option}: {q.options[OPTION_LETTERS.index(q.correct_option)]}"
              f"\n     sources={[index.by_id[c].citation for c in q.source_chunk_ids]}{flag}")

    results = {"topics": topics, "initial": [q.to_dict() for q in initial]}
    for name in ["rule", "agent"]:
        llm = OpenAILLM()
        policy = AgentPolicy(llm) if name == "agent" else RuleBasedPolicy()
        state = SessionState()
        for q in initial:
            state.add_question(q)
        ctl = QuizController(index, topics, llm, policy, state=state)
        ctl.queue.extend(initial)
        print(f"\n===== strategy: {name} =====")
        t, n_answered = time.time(), 0
        while not ctl.finished and n_answered < 14:
            q = ctl.current()
            choice = wrong(q) if n_answered < 2 or (q.purpose == "diagnostic" and n_answered < 4) else q.correct_option
            fb = ctl.answer(choice)
            n_answered += 1
            line = f"  {q.purpose:13} {'✓' if fb.attempt.is_correct else '✗'} [{q.topic}] → {fb.topic_state.status}"
            if fb.decision:
                line += f"\n      decision: {fb.decision.action} ({fb.decision.policy}) — {fb.decision.reason}"
            if fb.explanation:
                line += f"\n      explanation (supported={fb.explanation['supported']}): {fb.explanation['explanation'][:160]}"
            for note in fb.notes:
                line += f"\n      note: {note}"
            print(line)
        s = ctl.summary()
        print(f"  summary: {s['correct']}/{s['questions_answered']} correct, review={s['review_topics']}, "
              f"calls={s['model_calls']} {s['model_calls_by_purpose']}, {time.time() - t:.1f}s")
        results[name] = {"summary": s, "state": ctl.state.to_dict()}
    path = out / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    path.write_text(json.dumps(results, indent=2, ensure_ascii=False))
    print(f"\nsaved {path.relative_to(ROOT)}  (setup calls: {setup.meter.calls}, {setup.meter.seconds:.1f}s)")


if __name__ == "__main__":
    main(sys.argv[1:] or sorted(str(p) for p in (ROOT / "test_slide_docs").glob("2026-*.pdf")))
