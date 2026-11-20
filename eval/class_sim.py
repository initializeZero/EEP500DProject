"""Class-scale cost: N students make the same wrong answer, one after another, in separate sessions.

    python eval/class_sim.py --tasks eval/tasks/tasks_heldout3.jsonl --llm openai --n-tasks 30 --students 5

What a "confusion" means depends on the question and the chosen option, not on the student. So the Hybrid
Agent keeps a class-wide (question, option) cache: the first student pays for propose/verify/probe, later
students reuse the verified judgement and the probe question. A pure-LLM tutor re-reasons from scratch for
every student. This prints tokens per wrong answer by student index (1 … N), which is the curve the Agent
Lab plots, plus each strategy's decision accuracy on these tasks.

Strategies: history (no decision calls), llm_tutor (one big call per wrong answer), hybrid_cache (Hybrid
Agent with a class-wide cache). Rows go to eval/results/<stem>_classsim.csv.
"""
from __future__ import annotations

import argparse
import csv
import random
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import harness  # noqa: E402
from coursepilot.llm import DEFAULT_MODEL, OpenAILLM, ScriptedLLM  # noqa: E402
from coursepilot.policy import HistoryRulePolicy, HybridAgentPolicy, LLMTutorPolicy, MisconceptionCache  # noqa: E402
from coursepilot.retrieval import RetrievalIndex  # noqa: E402
from coursepilot.workflow import QuizController  # noqa: E402

STRATEGIES = ("history", "llm_tutor", "hybrid_cache")
LABELS = {"history": "History rule", "llm_tutor": "Pure-LLM tutor", "hybrid_cache": "Hybrid Agent + class cache"}


def one_task(task, strategy, n_students, course, make_llm):
    questions, topics, index = course
    cache = MisconceptionCache()   # class-wide for this question bank
    rows = []
    for k in range(1, n_students + 1):
        llm = make_llm()
        policy = {"history": HistoryRulePolicy, "llm_tutor": lambda: LLMTutorPolicy(llm),
                  "hybrid_cache": lambda: HybridAgentPolicy(llm, cache=cache, name="hybrid_cache")}[strategy]()
        row = {"id": task["id"], "group": task["tags"][0], "strategy": strategy, "student": k, "action": "",
               "preferred": False, "tokens": 0, "calls": 0, "cache_hit": "", "error": ""}
        try:
            st, cur = harness._build(task, questions, index)
            ctl = QuizController(index, topics, llm, policy, state=st)
            ctl.queue.append(cur)
            fb = ctl.answer(task["input"]["current"]["selected_option"])
            d = fb.decision
            row["action"] = d.action if d else "none"
            row["preferred"] = bool(d) and d.action == task["expected_call"]["name"]
            row["cache_hit"] = getattr(d, "cache_hit", "")
        except Exception as e:
            row["error"] = f"{type(e).__name__}: {e}"
        row["tokens"] = llm.meter.tokens_in + llm.meter.tokens_out
        row["calls"] = llm.meter.calls
        rows.append(row)
    return rows


def report(rows, n_students) -> str:
    present = [s for s in STRATEGIES if any(r["strategy"] == s for r in rows)]
    mean = lambda xs: sum(xs) / len(xs) if xs else float("nan")   # noqa: E731
    out = ["# Class-scale cost: tokens per wrong answer by student index", "",
           "| Student | " + " | ".join(LABELS[s] for s in present) + " |", "|---|" + "---|" * len(present)]
    for k in range(1, n_students + 1):
        out.append(f"| {k} | " + " | ".join(f"{mean([r['tokens'] for r in rows if r['strategy'] == s and r['student'] == k]):,.0f}"
                                           for s in present) + " |")
    out.append("| **Mean over the class** | " + " | ".join(
        f"**{mean([r['tokens'] for r in rows if r['strategy'] == s]):,.0f}**" for s in present) + " |")
    out.append("| Decision = preferred action | " + " | ".join(
        f"{mean([r['preferred'] for r in rows if r['strategy'] == s]):.0%}" for s in present) + " |")
    out.append("| Model calls per wrong answer | " + " | ".join(
        f"{mean([r['calls'] for r in rows if r['strategy'] == s]):.2f}" for s in present) + " |")
    return "\n".join(out) + "\n"


def main(args):
    tasks = harness.load_tasks(Path(args.tasks))
    rng = random.Random(7)
    conf = [t for t in tasks if t["tags"][0].startswith("confusion")]
    plain = [t for t in tasks if t["tags"][0].startswith("control")]
    half = args.n_tasks // 2
    tasks = rng.sample(conf, min(half, len(conf))) + rng.sample(plain, min(args.n_tasks - half, len(plain)))
    courses = {}
    for path in dict.fromkeys(t["course"] for t in tasks):
        chunks, topics, questions = harness.load_course(ROOT / path)
        courses[path] = (questions, topics, RetrievalIndex(chunks, use_embeddings=not args.no_embeddings))
    make_llm = (lambda: OpenAILLM(model=args.model)) if args.llm == "openai" else (lambda: ScriptedLLM(harness.stub_llm_script))
    jobs = [(t, s) for s in [x.strip() for x in args.strategies.split(",")] for t in tasks]
    print(f"{len(tasks)} tasks × {args.students} students · {len(jobs)} task-strategy chains · llm={args.llm}")
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        rows = [r for chunk in ex.map(lambda j: one_task(j[0], j[1], args.students, courses[j[0]["course"]], make_llm), jobs)
                for r in chunk]
    out = ROOT / "eval" / "results"
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{time.strftime('%Y%m%d-%H%M%S')}_{Path(args.tasks).stem}_{args.llm}_classsim"
    with (out / f"{stem}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    rep = report(rows, args.students)
    (out / f"{stem}_report.md").write_text(rep)
    print(rep)
    print(f"rows: eval/results/{stem}.csv")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default=str(ROOT / "eval" / "tasks" / "tasks_heldout3.jsonl"))
    ap.add_argument("--llm", choices=["stub", "openai"], default="stub")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--strategies", default=",".join(STRATEGIES))
    ap.add_argument("--n-tasks", type=int, default=30)
    ap.add_argument("--students", type=int, default=5)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--no-embeddings", action="store_true")
    main(ap.parse_args())
