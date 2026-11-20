"""Closed-loop evaluation with simulated learners: does the follow-up FIND OUT what the student believes?

    python eval/simulate_learners.py --tasks eval/tasks/tasks_heldout3.jsonl --llm openai

For every confusion task (a wrong answer whose chosen option reveals a specific confusion, labelled by
independent annotators), two simulated learners give that same wrong answer:

- misconception learner: really holds the confusion (it mixes up the asked concept with `confused_with`);
- slip learner:          knows both concepts; the wrong answer was careless.

From the outside the two are identical: same history, same wrong option. Each strategy runs its follow-up;
the SAME simulator (one fixed prompt per learner type, a separate model client that is not counted as the
strategy's cost) answers the follow-up question; the strategy then processes that answer.

Metrics (per strategy):
- diagnostic power: P(follow-up answered wrong | misconception) − P(wrong | slip). A follow-up that cannot
  tell the two learners apart scores 0.
- learner-model accuracy: after the second answer, the strategy's record says "confirmed" for the
  misconception learner and does not for the slip learner (rules keep no record, so they are right only
  for slip learners).
- remediation names both concepts: for misconception learners, the feedback after the second answer
  (explanation + next question) names both annotated concepts.
- model calls per episode (strategy only).

Limitations: the simulator is an LLM role-play with a fixed belief; it does not learn from explanations.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

import harness  # noqa: E402
from coursepilot.llm import DEFAULT_MODEL, OpenAILLM, ScriptedLLM  # noqa: E402
from coursepilot.models import OPTION_LETTERS  # noqa: E402
from coursepilot.retrieval import RetrievalIndex  # noqa: E402
from coursepilot.workflow import QuizController  # noqa: E402

SIM_SYSTEM = """You role-play a university student answering one multiple-choice question.
Your knowledge profile: {profile}
Answer exactly as this student would. Do not second-guess the profile.
Return JSON only: {{"answer": "A|B|C|D"}}"""

PROFILES = {
    "misconception": ("You understand the course reasonably well, except for one persistent misconception: you mix up "
                      "{asked} with {confused}. You believe that what is true of {confused} is true of {asked}. Whenever "
                      "a question involves either of them, you answer according to this mix-up. Otherwise you answer correctly."),
    "slip": ("You understand the course well, including exactly how {asked} differs from {confused}. Your previous wrong "
             "answer was a careless slip. Answer correctly."),
}
STRATEGIES = ("history", "llm_tutor", "agent", "hybrid_noprobe", "hybrid_nomemory", "hybrid")


def simulate(sim_llm, kind: str, mis: dict, q) -> str:
    profile = PROFILES[kind].format(asked=", ".join(mis["asked_terms"]) or "the concept asked", confused=mis["confused_with"])
    opts = "\n".join(f"{L}. {o}" for L, o in zip(OPTION_LETTERS, q.options))
    data = sim_llm.json_call(SIM_SYSTEM.format(profile=profile), f"{q.prompt}\n{opts}", purpose="simulated_learner")
    a = str(data.get("answer", "")).strip().upper()[:1]
    return a if a in OPTION_LETTERS else "A"


def episode(task, strategy, kind, run_no, course, make_llm, make_sim):
    questions, topics, index = course
    llm, sim = make_llm(), make_sim()
    policy = {"history": harness.HistoryRulePolicy, "agent": lambda: harness.AgentPolicy(llm),
              "llm_tutor": lambda: harness.LLMTutorPolicy(llm),
              "hybrid_noprobe": lambda: harness.HybridAgentPolicy(llm, probe=False, name="hybrid_noprobe"),
              "hybrid_nomemory": lambda: harness.HybridAgentPolicy(llm, memory=False, name="hybrid_nomemory"),
              "hybrid": lambda: harness.HybridAgentPolicy(llm)}[strategy]()
    row = {"id": task["id"], "strategy": strategy, "learner": kind, "run": run_no, "first_action": "", "probe": False,
           "q2": False, "q2_wrong": "", "q2_trap": "", "second_action": "", "belief": "", "belief_correct": False,
           "remediation_targets": "", "calls": 0, "tokens": 0, "error": ""}
    try:
        st, cur = harness._build(task, questions, index)
        ctl = QuizController(index, topics, llm, policy, state=st)
        ctl.queue.append(cur)
        fb1 = ctl.answer(task["input"]["current"]["selected_option"])
        row["first_action"] = fb1.decision.action if fb1.decision else "none"
        q2 = fb1.next_question
        if q2 is not None:
            row["q2"], row["probe"] = True, bool(q2.trap_option)
            ans = simulate(sim, kind, task["misconception"], q2)
            row["q2_wrong"] = ans != q2.correct_option
            row["q2_trap"] = bool(q2.trap_option) and ans == q2.trap_option
            fb2 = ctl.answer(ans)
            row["second_action"] = fb2.decision.action if fb2.decision else ("correct" if fb2.attempt.is_correct else "none")
            if kind == "misconception":
                row["remediation_targets"] = harness.targets_confusion(task, harness.followup_text(fb2.explanation, fb2.next_question))
        m = next((m for m in ctl.state.misconceptions if m["topic"] == cur.topic), None)
        row["belief"] = m["status"] if m else "none"
        row["belief_correct"] = (row["belief"] == "confirmed") == (kind == "misconception")
    except Exception as e:   # a crash is a failed episode
        row["error"] = f"{type(e).__name__}: {e}"
    row["calls"] = llm.meter.calls
    row["tokens"] = llm.meter.tokens_in + llm.meter.tokens_out
    return row


def mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def report(rows, n_tasks) -> str:
    L = {"history": "History rule", "llm_tutor": "Pure-LLM tutor", "agent": "Single-call Agent (v3)",
         "hybrid_noprobe": "Hybrid − probe", "hybrid_nomemory": "Hybrid − memory", "hybrid": "Hybrid Agent"}
    present = [s for s in STRATEGIES if any(r["strategy"] == s for r in rows)]
    out = [f"# Simulated learners — {n_tasks} confusion tasks × 2 learner types", "",
           "| Metric | " + " | ".join(L[s] for s in present) + " |", "|---|" + "---|" * len(present)]

    def cell(s, f, kind=None):
        rs = [r for r in rows if r["strategy"] == s and (kind is None or r["learner"] == kind)]
        return f(rs)
    wrong = lambda rs: mean(r["q2_wrong"] is True for r in rs if r["q2"])   # noqa: E731
    lines = [
        ("Follow-up wrong · misconception learner", lambda s: f"{cell(s, wrong, 'misconception'):.0%}"),
        ("Follow-up wrong · slip learner", lambda s: f"{cell(s, wrong, 'slip'):.0%}"),
        ("**Diagnostic power** (difference)", lambda s: f"**{cell(s, wrong, 'misconception') - cell(s, wrong, 'slip'):+.0%}**"),
        ("Follow-up is a designed probe (has a trap)", lambda s: f"{cell(s, lambda rs: mean(r['probe'] for r in rs if r['q2'])):.0%}"),
        ("Belief right · misconception learner (confirmed)", lambda s: f"{cell(s, lambda rs: mean(r['belief_correct'] for r in rs), 'misconception'):.0%}"),
        ("Belief right · slip learner (not confirmed)", lambda s: f"{cell(s, lambda rs: mean(r['belief_correct'] for r in rs), 'slip'):.0%}"),
        ("**Learner-model accuracy** (both)", lambda s: f"**{cell(s, lambda rs: mean(r['belief_correct'] for r in rs)):.0%}**"),
        ("Remediation names both concepts · misconception", lambda s: f"{cell(s, lambda rs: mean(r['remediation_targets'] is True for r in rs if r['remediation_targets'] != ''), 'misconception'):.0%}"),
        ("Model calls per episode (strategy only)", lambda s: f"{cell(s, lambda rs: mean(r['calls'] for r in rs)):.2f}"),
        ("Tokens per episode (strategy only)", lambda s: f"{cell(s, lambda rs: mean(r['tokens'] for r in rs)):,.0f}"),
        ("Crashed episodes", lambda s: f"{cell(s, lambda rs: sum(bool(r['error']) for r in rs))}"),
    ]
    for label, f in lines:
        out.append(f"| {label} | " + " | ".join(f(s) for s in present) + " |")
    return "\n".join(out) + "\n"


def main(args):
    tasks = [t for t in harness.load_tasks(Path(args.tasks)) if t.get("misconception")]
    if args.limit:
        tasks = tasks[:args.limit]
    courses = {}
    for path in dict.fromkeys(t["course"] for t in tasks):
        chunks, topics, questions = harness.load_course(ROOT / path)
        courses[path] = (questions, topics, RetrievalIndex(chunks, use_embeddings=not args.no_embeddings))
    if args.llm == "openai":
        make_llm = lambda: OpenAILLM(model=args.model)   # noqa: E731
        make_sim = lambda: OpenAILLM(model=args.model)   # noqa: E731
    else:
        make_llm = lambda: ScriptedLLM(harness.stub_llm_script)   # noqa: E731
        make_sim = lambda: ScriptedLLM(lambda p, s, u: {"answer": "B"})   # noqa: E731
    strategies = [s.strip() for s in args.strategies.split(",")]
    jobs = [(t, s, k, i) for i in range(1, args.runs + 1) for s in strategies for k in PROFILES for t in tasks]
    print(f"{len(tasks)} confusion tasks · {len(jobs)} episodes · llm={args.llm}")
    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        rows = list(ex.map(lambda j: episode(*j, courses[j[0]["course"]], make_llm, make_sim), jobs))
    out = ROOT / "eval" / "results"
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{time.strftime('%Y%m%d-%H%M%S')}_simlearners_{Path(args.tasks).stem}_{args.llm}"
    with (out / f"{stem}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    rep = report(rows, len(tasks))
    (out / f"{stem}_report.md").write_text(rep)
    print(rep)
    print(f"rows: eval/results/{stem}.csv")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default=str(ROOT / "eval" / "tasks" / "tasks_heldout3.jsonl"))
    ap.add_argument("--llm", choices=["stub", "openai"], default="stub")
    ap.add_argument("--model", default=DEFAULT_MODEL)
    ap.add_argument("--strategies", default="history,llm_tutor,hybrid_noprobe,hybrid_nomemory,hybrid")
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--no-embeddings", action="store_true")
    main(ap.parse_args())
