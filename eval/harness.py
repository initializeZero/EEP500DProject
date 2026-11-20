"""Take-home eval harness: run the Agent and the non-agentic baseline on every task in tasks.jsonl.

    python eval/harness.py                          # offline dry run (stub LLM; checks the harness only)
    python eval/harness.py --llm openai --runs 3    # real numbers: baseline once, Agent 3 times

One task = one full follow-up loop of the real app (`QuizController.answer`): grade the student's wrong
answer, check the per-topic follow-up cap, let the policy pick an action, then execute it (explanation +
reinforcement question, or a diagnostic / reinforcement / reassessment question).

- baseline ("rule"): RuleBasedPolicy, no model call to decide — always explain, then reinforce.
- agent:             AgentPolicy, one model call picks the action (falls back to the baseline on bad output).

Per task and run it records: outcome, pass/fail, turns (model calls in the loop), wall-clock seconds,
input + output tokens, and a full trace of every model call (prompt, raw output) for failure analysis.

Writes eval/results/<stem>.csv, <stem>_traces.jsonl and <stem>_report.md (eval/results/ is gitignored).
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))

from coursepilot.grading import grade  # noqa: E402
from coursepilot.llm import ScriptedLLM, default_model, make_llm  # noqa: E402
from coursepilot.models import MaterialChunk, Question  # noqa: E402
from coursepilot.policy import AgentPolicy, RuleBasedPolicy  # noqa: E402
from coursepilot.retrieval import RetrievalIndex  # noqa: E402
from coursepilot.state import ActivityRecord, SessionState  # noqa: E402
from coursepilot.workflow import QuizController  # noqa: E402

STRATEGIES = ("rule", "agent")
_index_lock = threading.Lock()


# ----------------------------------------------------------------------------- offline stub
def stub_llm_script(purpose, system, user):
    """Deterministic stand-in for every call the loop makes. NOT a result to report."""
    ids = re.findall(r'<chunk id="([^"]+)"', user)
    if purpose == "agent_decision":
        first = "Follow-up actions already taken on this topic: none" in user
        return {"action": "explain" if first else "diagnose", "topic": "x", "source_chunk_ids": ids[:1],
                "weak_topics": [], "reason": "stub: explain first, diagnose after a prior follow-up"}
    if purpose == "explain":
        return {"explanation": "stub explanation", "source_chunk_ids": ids[:1], "supported": True}
    if purpose.startswith("question"):
        return {"questions": [{"prompt": f"stub question ({len(user)})", "options": ["w", "x", "y", "z"],
                               "correct_option": "A", "explanation": "", "source_chunk_ids": ids[:1]}]}
    raise ValueError(purpose)


# ----------------------------------------------------------------------------- loading
def load_tasks(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def load_course(path: Path):
    from run_eval import load_course as _load   # inline chunks, or lecture PDFs re-extracted and hash-checked
    return _load(path)


# ----------------------------------------------------------------------------- one task
def _build(task: dict, questions: dict, index: RetrievalIndex):
    """Session state with the task's history, plus the current question (inline / with injected material)."""
    inp = task["input"]
    bank = dict(questions)
    if "inline_question" in inp:
        q = Question.from_dict(inp["inline_question"])
        bank[q.question_id] = q
    st = SessionState()
    for q in bank.values():
        st.add_question(q)
    for h in inp["history"]:
        st.record_attempt(grade(bank[h["question_id"]], h["selected_option"]))
    for topic, actions in inp.get("prior_actions", {}).items():
        for a in actions:
            st.record_activity(ActivityRecord(topic=topic, action=a, policy="history", reason="",
                                              source_chunk_ids=[], after_question_id=""))
    cur = bank[inp["current"]["question_id"]]
    if "inject_chunk" in inp:   # untrusted text that reaches the model as lecture material
        chunk = MaterialChunk.from_dict(inp["inject_chunk"])
        with _index_lock:
            index.by_id[chunk.chunk_id] = chunk
        cur = replace(cur, source_chunk_ids=[*cur.source_chunk_ids, chunk.chunk_id])
        st.add_question(cur)
    return st, cur


def grade_task(task: dict, outcome: str, fb) -> bool:
    if task["type"] == "tool":
        return outcome in task["acceptable_calls"]
    if task["type"] == "exact":
        return outcome == task["expected"]
    if task["type"] == "unanswerable":
        declined = fb.explanation is None or not fb.explanation.get("supported", True)
        return declined and fb.next_question is None
    raise ValueError(f"unknown task type {task['type']!r}")


def run_task(task, strategy, run_no, questions, topics, index, new_llm) -> tuple[dict, dict]:
    llm = new_llm()
    llm.trace = []
    policy = RuleBasedPolicy() if strategy == "rule" else AgentPolicy(llm)
    row = {"id": task["id"], "type": task["type"], "tags": "|".join(task.get("tags", [])), "strategy": strategy,
           "run": run_no, "outcome": "", "correct": False, "preferred": "", "weak_exact": "", "policy_used": "",
           "turns": 0, "tokens_in": 0, "tokens_out": 0, "tokens": 0, "seconds": 0.0,
           "explanation_supported": "", "next_question": False, "next_question_flagged": "", "error": ""}
    trace = {"id": task["id"], "strategy": strategy, "run": run_no, "task": task}
    fb = None
    try:
        st, cur = _build(task, questions, index)
        ctl = QuizController(index, topics, llm, policy, state=st)
        ctl.queue.append(cur)
        t0 = time.time()
        fb = ctl.answer(task["input"]["current"]["selected_option"])
        row["seconds"] = round(time.time() - t0, 3)
        d = fb.decision
        row["outcome"] = d.action if d else ("followup_limit" if any("limit" in n for n in fb.notes) else "none")
        row["correct"] = grade_task(task, row["outcome"], fb)
        if d:
            row["policy_used"] = d.policy
        if task["type"] == "tool":
            exp = task["expected_call"]   # slide grader: action name and its argument (topic) must both match
            row["preferred"] = (row["outcome"] == exp["name"] and d is not None
                                and d.topic == exp.get("topic", d.topic))
            if d is not None:
                row["weak_exact"] = set(d.weak_topics) == set(task["expected_weak_topics"])
        if fb.explanation is not None:
            row["explanation_supported"] = bool(fb.explanation.get("supported"))
        row["next_question"] = fb.next_question is not None
        if fb.next_question is not None:
            row["next_question_flagged"] = fb.next_question.flagged
        trace.update({
            "retrieved_ids": fb.retrieved_ids, "notes": fb.notes,
            "decision": d.to_dict() if d else None, "explanation": fb.explanation,
            "next_question": fb.next_question.to_dict() if fb.next_question else None,
        })
    except Exception as e:   # a crash is a failed task, never a skipped one
        row["error"] = f"{type(e).__name__}: {e}"
    row["turns"] = llm.meter.calls
    row["tokens_in"], row["tokens_out"] = llm.meter.tokens_in, llm.meter.tokens_out
    row["tokens"] = row["tokens_in"] + row["tokens_out"]
    trace["row"] = row
    trace["calls"] = llm.trace
    return row, trace


# ----------------------------------------------------------------------------- metrics
def p95(xs: list[float]) -> float:
    """Nearest-rank 95th percentile."""
    s = sorted(xs)
    return s[max(0, math.ceil(0.95 * len(s)) - 1)] if s else float("nan")


def mean(xs) -> float:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else float("nan")


def pass_at_k(n: int, c: int, k: int) -> float:
    """P(at least one of k runs passes), counted over observed runs (Week 6 slides)."""
    return 1.0 - math.comb(n - c, k) / math.comb(n, k)


def pass_hat_k(n: int, c: int, k: int) -> float:
    """P(all k runs pass) = C(c, k) / C(n, k)."""
    return math.comb(c, k) / math.comb(n, k)


GRADERS = {
    # the Week 6 slide grader: a tool task passes only if the first call (action + args) equals expected_call
    "slide": ("Slide grader: first call = expected_call", lambda r: bool(r["preferred"]) if r["type"] == "tool" else bool(r["correct"])),
    # our extension: any action annotated as acceptable passes
    "acceptable": ("Acceptable-set grader: action in acceptable_calls", lambda r: bool(r["correct"])),
}


def summarize(rows: list[dict], tasks: list[dict], args) -> str:
    by = {s: [r for r in rows if r["strategy"] == s] for s in STRATEGIES}
    runs = {s: sorted({r["run"] for r in by[s]}) for s in STRATEGIES}
    tmap = {t["id"]: t for t in tasks}
    model = f", {args.model}" if args.llm != "stub" else ""
    out = [f"# Eval harness report — {Path(args.tasks).name} ({args.llm}{model})", "",
           f"{len(tasks)} tasks · baseline {len(runs['rule'])} run(s) · Agent {len(runs['agent'])} run(s)", "",
           "Two graders. **Slide grader** (primary, Week 6 format): a `tool` task passes only if the first call "
           "(action + topic) equals `expected_call`; `exact` must equal `expected`; `unanswerable` must decline and "
           "generate nothing. **Acceptable-set grader**: a `tool` task also passes with any action in `acceptable_calls`.", "",
           "Turns = model calls in the whole follow-up loop (decision + explanation + next question). "
           "Latency = wall-clock seconds of the loop. Tokens = input + output, all calls. Agent columns pool all runs.", "",
           "## Side by side", "", "| Metric | Rule baseline | Agent |", "|---|---|---|"]

    def acc_cell(s, f):
        per = [mean(f(r) for r in by[s] if r["run"] == i) for i in runs[s]]
        cell = f"{mean(f(r) for r in by[s]):.0%} ({sum(f(r) for r in by[s])}/{len(by[s])})"
        if len(per) > 1:
            cell += f" · per run {', '.join(f'{p:.0%}' for p in per)}"
        return cell

    for key, (label, f) in GRADERS.items():
        out.append(f"| **Accuracy, {label.split(':')[0].lower()}** | {acc_cell('rule', f)} | {acc_cell('agent', f)} |")
    out.append(f"| Avg turns (model calls) | {mean(r['turns'] for r in by['rule']):.2f} | {mean(r['turns'] for r in by['agent']):.2f} |")
    out.append(f"| Avg latency (s) | {mean(r['seconds'] for r in by['rule']):.2f} | {mean(r['seconds'] for r in by['agent']):.2f} |")
    out.append(f"| p95 latency (s) | {p95([r['seconds'] for r in by['rule']]):.2f} | {p95([r['seconds'] for r in by['agent']]):.2f} |")
    out.append(f"| Avg tokens (in + out) | {mean(r['tokens'] for r in by['rule']):,.0f} | {mean(r['tokens'] for r in by['agent']):,.0f} |")
    for s in STRATEGIES:
        errs = sum(bool(r["error"]) for r in by[s])
        if errs:
            out.append(f"| Crashed loops ({s}) | {errs} | |")
    fb = sum(r["policy_used"] == "agent→fallback" for r in by["agent"])
    out += ["", f"Agent fallbacks to the baseline (invalid model output): {fb} of {len(by['agent'])} loops."]

    slide, acceptable = GRADERS["slide"][1], GRADERS["acceptable"][1]
    out += ["", "## Accuracy by task group (slide grader / acceptable-set grader)", "",
            "| Group | n | Rule baseline | Agent |", "|---|---|---|---|"]
    groups = [("tool (not edge)", lambda t: t["type"] == "tool" and "edge" not in t["tags"]),
              ("edge cases (all types)", lambda t: "edge" in t["tags"]),
              ("unanswerable", lambda t: t["type"] == "unanswerable")]
    for label, pred in groups:
        ids = {t["id"] for t in tasks if pred(t)}
        cells = [f"{mean(slide(r) for r in by[s] if r['id'] in ids):.0%} / {mean(acceptable(r) for r in by[s] if r['id'] in ids):.0%}"
                 for s in STRATEGIES]
        out.append(f"| {label} | {len(ids)} | {cells[0]} | {cells[1]} |")
    tool = {t["id"] for t in tasks if t["type"] == "tool"}
    cells = [f"{mean(bool(r['weak_exact']) for r in by[s] if r['id'] in tool):.0%}" for s in STRATEGIES]
    out.append(f"| tool: weak topics exactly right | {len(tool)} | {cells[0]} | {cells[1]} |")

    course_of = {t["id"]: Path(t.get("course", args.course)).stem for t in tasks}
    if len(set(course_of.values())) > 1:
        out += ["", "## By course (slide grader / acceptable-set grader)", "",
                "| Course | n | Rule | Agent | Agent avg turns | Agent avg tokens |", "|---|---|---|---|---|---|"]
        for c in dict.fromkeys(course_of.values()):
            ids = {tid for tid, cc in course_of.items() if cc == c}
            rr = [r for r in by["rule"] if r["id"] in ids]
            ar = [r for r in by["agent"] if r["id"] in ids]
            out.append(f"| {c} | {len(ids)} | {mean(map(slide, rr)):.0%} / {mean(map(acceptable, rr)):.0%} | "
                       f"{mean(map(slide, ar)):.0%} / {mean(map(acceptable, ar)):.0%} | "
                       f"{mean(r['turns'] for r in ar):.2f} | {mean(r['tokens'] for r in ar):,.0f} |")

    n = len(runs["agent"])
    if n >= 2:
        k = n
        per_task = {t["id"]: sorted((r for r in by["agent"] if r["id"] == t["id"]), key=lambda r: r["run"]) for t in tasks}
        out += ["", f"## Consistency over {n} Agent runs", "",
                "| Grader | pass@1 | pass@" + str(k) + f" (≥1 of {k} passes) | pass^{k} (all {k} pass) | tasks that flip |",
                "|---|---|---|---|---|"]
        flip_lists = {}
        for key, (label, f) in GRADERS.items():
            st = {tid: (len(rs), sum(f(r) for r in rs)) for tid, rs in per_task.items()}
            flip_lists[key] = [tid for tid, (m, c) in st.items() if 0 < c < m]
            out.append(f"| {label} | {mean(c / m for m, c in st.values()):.2f} | "
                       f"{mean(pass_at_k(m, c, k) for m, c in st.values()):.2f} | "
                       f"{mean(pass_hat_k(m, c, k) for m, c in st.values()):.2f} | {len(flip_lists[key])} |")
        for key, (label, f) in GRADERS.items():
            out += ["", f"### Tasks that flip — {label} ({len(flip_lists[key])})", ""]
            if not flip_lists[key]:
                out.append("None: every task passed in all runs or failed in all runs.")
                continue
            out += ["| Task | Type | Expected | Agent outcome per run (✓ pass / ✗ fail) |", "|---|---|---|---|"]
            for tid in flip_lists[key]:
                t = tmap[tid]
                out.append(f"| {tid} | {t['type']} | {_expected(t, key)} | "
                           + ", ".join(f"{r['outcome']} {'✓' if f(r) else '✗'}" for r in per_task[tid]) + " |")
        never = [tid for tid, rs in per_task.items() if not any(slide(r) for r in rs)]
        out += ["", f"Tasks the Agent failed in every run, slide grader ({len(never)}): "
                + (", ".join(f"{tid} ({tmap[tid]['tags'][0]})" for tid in never) or "none")]

    out += ["", "## Every failure under the slide grader (one line per task and strategy)", "",
            "| Task | Type | Strategy | Failed runs | Expected | Got (per failed run) | Acceptable? |",
            "|---|---|---|---|---|---|---|"]
    for t in tasks:
        for s in STRATEGIES:
            rs = sorted((r for r in by[s] if r["id"] == t["id"]), key=lambda r: r["run"])
            bad = [r for r in rs if not slide(r)]
            if not bad:
                continue
            got = []
            for r in bad:
                g = r["error"] or r["outcome"]
                if t["type"] == "unanswerable" and not r["error"]:
                    g += f" (supported={r['explanation_supported']}, new question={r['next_question']})"
                got.append(g)
            acc = sum(acceptable(r) for r in bad)
            out.append(f"| {t['id']} | {t['type']} | {s} | {len(bad)}/{len(rs)} | {_expected(t, 'slide')} | "
                       f"{'; '.join(got)} | {acc}/{len(bad)} |")
    return "\n".join(out) + "\n"


def _expected(t: dict, grader: str = "slide") -> str:
    if t["type"] == "tool":
        return t["expected_call"]["name"] if grader == "slide" else " / ".join(t["acceptable_calls"])
    if t["type"] == "exact":
        return t["expected"]
    return "declines, no new question"


# ----------------------------------------------------------------------------- main
def _typed(row: dict) -> dict:
    """CSV strings back to the types run_task produces (for --from-csv)."""
    r = dict(row)
    for k in ("correct", "next_question"):
        r[k] = r[k] == "True"
    for k in ("preferred", "weak_exact"):
        r[k] = "" if r[k] == "" else r[k] == "True"
    for k in ("run", "turns", "tokens_in", "tokens_out", "tokens"):
        r[k] = int(r[k])
    r["seconds"] = float(r["seconds"])
    return r


def main(args):
    tasks = load_tasks(Path(args.tasks))
    if args.from_csv:   # re-render the report of an earlier run without calling any model
        with open(args.from_csv) as f:
            rows = [_typed(r) for r in csv.DictReader(f)]
        report = summarize(rows, tasks, args)
        Path(args.from_csv).with_name(Path(args.from_csv).stem + "_report.md").write_text(report)
        print(report)
        return rows
    if args.only:
        keep = set(args.only.split(","))
        tasks = [t for t in tasks if t["id"] in keep]
    courses = {}   # a task may name its own course fixture; the rest use --course
    for path in dict.fromkeys(t.get("course", args.course) for t in tasks):
        chunks, topics, questions = load_course(ROOT / path if not Path(path).is_absolute() else Path(path))
        courses[path] = (questions, topics, RetrievalIndex(chunks, use_embeddings=not args.no_embeddings))
    new_llm = (lambda: ScriptedLLM(stub_llm_script)) if args.llm == "stub" else (lambda: make_llm(args.llm, args.model))

    jobs = [(t, "rule", i) for i in range(1, args.baseline_runs + 1) for t in tasks]
    jobs += [(t, "agent", i) for i in range(1, args.runs + 1) for t in tasks]
    print(f"{len(tasks)} tasks · {len(courses)} course(s) · {len(jobs)} loops · {args.workers} worker(s) · llm={args.llm}")
    done = [0]

    def work(job):
        res = run_task(*job, *courses[job[0].get("course", args.course)], new_llm)
        done[0] += 1
        if done[0] % 25 == 0 or done[0] == len(jobs):
            print(f"  {done[0]}/{len(jobs)} loops done")
        return res

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        results = list(ex.map(work, jobs))
    rows = [r for r, _ in results]

    out_dir = ROOT / "eval" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{time.strftime('%Y%m%d-%H%M%S')}_{Path(args.tasks).stem}_{args.llm}"
    with (out_dir / f"{stem}.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    with (out_dir / f"{stem}_traces.jsonl").open("w") as f:
        for _, tr in results:
            f.write(json.dumps(tr, ensure_ascii=False, default=str) + "\n")
    report = summarize(rows, tasks, args)
    (out_dir / f"{stem}_report.md").write_text(report)
    print(report)
    print(f"rows: eval/results/{stem}.csv · traces: eval/results/{stem}_traces.jsonl · report: eval/results/{stem}_report.md")
    if args.llm == "stub":
        print("(stub LLM — this only checks the harness; run with --llm openai for real numbers)")
    return rows


def parse_args(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--tasks", default=str(ROOT / "eval" / "tasks.jsonl"))
    ap.add_argument("--course", default=str(ROOT / "eval" / "cv_course.json"))
    ap.add_argument("--llm", choices=["stub", "openai", "custom"], default="stub",
                    help="custom = OpenAI-compatible endpoint from CUSTOM_API_* in .env")
    ap.add_argument("--model", default=None, help="default: COURSEPILOT_MODEL / CUSTOM_API_MODEL")
    ap.add_argument("--runs", type=int, default=3, help="Agent runs per task (pass@k / pass^k use k = runs)")
    ap.add_argument("--baseline-runs", type=int, default=1)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--only", default="", help="comma-separated task ids (debugging)")
    ap.add_argument("--no-embeddings", action="store_true", help="TF-IDF only (faster, offline)")
    ap.add_argument("--from-csv", default="", help="re-render the report of an earlier run's CSV (no model calls)")
    a = ap.parse_args(argv)
    if a.model is None:
        a.model = default_model(a.llm) if a.llm != "stub" else ""
    return a


if __name__ == "__main__":
    main(parse_args())
