"""Compare the rule-based baseline and the Agent policy on annotated scenarios.

    python eval/run_eval.py                 # offline dry run (stub LLM, checks the harness)
    python eval/run_eval.py --llm openai    # real Agent strategy (needs OPENAI_API_KEY)
    python eval/run_eval.py --scenarios eval/cv_scenarios.json --llm openai --repeats 3   # real course

Writes eval/results/<timestamp>.csv and prints a per-strategy summary.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from coursepilot.grading import grade  # noqa: E402
from coursepilot.llm import ScriptedLLM, make_llm  # noqa: E402
from coursepilot.models import MaterialChunk, Question  # noqa: E402
from coursepilot.policy import AgentPolicy, RuleBasedPolicy  # noqa: E402
from coursepilot.retrieval import RetrievalIndex  # noqa: E402
from coursepilot.state import ActivityRecord, SessionState  # noqa: E402
from coursepilot.workflow import QuizController  # noqa: E402


def stub_agent(purpose, system, user):
    """Deterministic stand-in so the harness runs offline. NOT a result to report."""
    first = "Follow-up actions already taken on this topic: none" in user
    return {"action": "explain" if first else "diagnose", "topic": "x", "source_chunk_ids": [],
            "reason": "stub: explain first, diagnose after a prior follow-up"}


def load_course(path: Path):
    """Fixture with inline chunks (sample course) or with source_files (real course; text re-extracted)."""
    d = json.loads(path.read_text())
    if "chunks" in d:
        chunks = [MaterialChunk.from_dict(c) for c in d["chunks"]]
    else:
        import hashlib
        from coursepilot.parsing import parse_files
        files = [ROOT / f["path"] for f in d["source_files"]]
        missing = [str(f) for f in files if not f.exists()]
        if missing:
            sys.exit(f"lecture files missing (they are not in git): {missing}")
        for f, meta in zip(files, d["source_files"]):
            if hashlib.sha256(f.read_bytes()).hexdigest() != meta["sha256"]:
                sys.exit(f"{f.name} differs from the file the fixture was built from")
        chunks = parse_files(files).chunks
        counts = {}
        for c in chunks:
            counts[c.file_name] = counts.get(c.file_name, 0) + 1
        for f, meta in zip(files, d["source_files"]):
            if counts.get(f.name) != meta["chunks"]:
                sys.exit(f"{f.name}: chunking changed ({counts.get(f.name)} vs {meta['chunks']}); rebuild the fixture")
    questions = {q["question_id"]: Question.from_dict(q) for q in d["questions"]}
    return chunks, d["topics"], questions


def build_state(sc: dict, questions: dict) -> SessionState:
    st = SessionState()
    for q in questions.values():
        st.add_question(q)
    for h in sc["history"]:
        st.record_attempt(grade(questions[h["question_id"]], h["selected_option"]))
    for topic, actions in sc.get("prior_actions", {}).items():
        for a in actions:
            st.record_activity(ActivityRecord(topic=topic, action=a, policy="history", reason="", source_chunk_ids=[],
                                              after_question_id=""))
    return st


def _f1(pred: set, gold: set) -> tuple[float, float]:
    p = len(pred & gold) / len(pred) if pred else (1.0 if not gold else 0.0)
    r = len(pred & gold) / len(gold) if gold else 1.0
    return p, r


def run(args):
    sc_path = Path(args.scenarios)
    spec = json.loads(sc_path.read_text())
    chunks, topics, questions = load_course(sc_path.parent / spec["course"])
    index = RetrievalIndex(chunks, use_embeddings=not args.no_embeddings)

    # grading sanity check: the stored key must always grade as correct, every other option as wrong
    grading_ok = all(grade(q, L).is_correct == (L == q.correct_option) for q in questions.values() for L in "ABCD")

    llm = ScriptedLLM(stub_agent) if args.llm == "stub" else make_llm(args.llm, args.model)
    policies = {"rule": RuleBasedPolicy(), "agent": AgentPolicy(llm)}
    repeats = {"rule": 1, "agent": args.repeats}          # the baseline is deterministic

    rows = []
    for name, policy in policies.items():
        for run_no in range(1, repeats[name] + 1):
            for sc in spec["scenarios"]:
                state = build_state(sc, questions)
                q = questions[sc["current"]["question_id"]]
                attempt = grade(q, sc["current"]["selected_option"])
                assert not attempt.is_correct, f"{sc['id']}: 'current' must be an incorrect answer"
                state.record_attempt(attempt)
                ctl = QuizController(index, topics, llm, policy, state=state)
                t0 = time.time()
                d = policy.decide(ctl._context(q, attempt))
                elapsed = time.time() - t0

                predicted_weak, expected_weak = set(d.weak_topics), set(sc["expected_weak_topics"])
                wp, wr = _f1(predicted_weak, expected_weak)
                topic_chunks = set(topics.get(q.topic, [])) | set(q.source_chunk_ids)
                rows.append({
                    "scenario": sc["id"], "category": sc.get("category", ""), "strategy": name, "run": run_no,
                    "action": d.action, "policy_used": d.policy,
                    "preferred": sc.get("preferred_action", ""), "acceptable": "|".join(sc["acceptable_actions"]),
                    "action_acceptable": d.action in sc["acceptable_actions"],
                    "action_preferred": d.action == sc.get("preferred_action"),
                    "weak_topics_exact": predicted_weak == expected_weak,
                    "weak_topic_precision": round(wp, 3), "weak_topic_recall": round(wr, 3),
                    "predicted_weak": "|".join(sorted(predicted_weak)), "expected_weak": "|".join(sorted(expected_weak)),
                    "citations_present": bool(d.source_chunk_ids),
                    "citations_on_topic": bool(d.source_chunk_ids) and set(d.source_chunk_ids) <= topic_chunks,
                    "grading_correct": grading_ok, "model_calls": d.model_calls, "seconds": round(elapsed, 3),
                    "reason": d.reason,
                })
            if name == "agent":
                print(f"  agent run {run_no}/{repeats[name]} done")

    out_dir = ROOT / "eval" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"{time.strftime('%Y%m%d-%H%M%S')}_{Path(args.scenarios).stem}_{args.llm}"
    out = out_dir / f"{stem}.csv"
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    report = summarize(rows, grading_ok, args)
    (out_dir / f"{stem}_report.md").write_text(report)
    print(report)
    print(f"results: {out.relative_to(ROOT)}  report: {(out_dir / f'{stem}_report.md').relative_to(ROOT)}")
    if args.llm == "stub":
        print("(stub LLM — this only checks the harness; run with --llm openai for real numbers)")


METRICS = [("action_acceptable", "Action acceptable"), ("action_preferred", "Action = preferred"),
           ("weak_topics_exact", "Weak topics exact"), ("weak_topic_precision", "Weak-topic precision"),
           ("weak_topic_recall", "Weak-topic recall"), ("citations_on_topic", "Citations on topic")]


def _mean(rows, k):
    return sum(float(r[k]) for r in rows) / len(rows) if rows else float("nan")


def _std(xs):
    if len(xs) < 2:
        return 0.0
    m = sum(xs) / len(xs)
    return (sum((x - m) ** 2 for x in xs) / (len(xs) - 1)) ** 0.5


def summarize(rows, grading_ok, args) -> str:
    out = [f"# Evaluation report — {Path(args.scenarios).name} ({args.llm}"
           + (f", {args.model}" if args.llm != "stub" else "") + ")", ""]
    by = {n: [r for r in rows if r["strategy"] == n] for n in ("rule", "agent")}
    runs = sorted({r["run"] for r in by["agent"]})
    n_sc = len({r["scenario"] for r in rows})
    out += [f"{n_sc} scenarios · baseline 1 run (deterministic) · Agent {len(runs)} run(s) · "
            f"grading check on all fixture keys: {'pass' if grading_ok else 'FAIL'}", "",
            "| Metric | Rule baseline | Agent (mean ± sd over runs) |", "|---|---|---|"]
    for k, label in METRICS:
        per_run = [_mean([r for r in by["agent"] if r["run"] == i], k) for i in runs]
        out.append(f"| {label} | {_mean(by['rule'], k):.0%} | {sum(per_run) / len(per_run):.0%} ± {_std(per_run):.0%} |")
    out.append(f"| Model calls / decision | {_mean(by['rule'], 'model_calls'):.2f} | {_mean(by['agent'], 'model_calls'):.2f} |")
    out.append(f"| Seconds / decision | {_mean(by['rule'], 'seconds'):.2f} | {_mean(by['agent'], 'seconds'):.2f} |")
    fb = sum(r["policy_used"] == "agent→fallback" for r in by["agent"])
    out += ["", f"Agent fallbacks to baseline: {fb} of {len(by['agent'])} decisions.", "",
            "## By scenario category (action acceptable / preferred)", "",
            "| Category | n | Rule | Agent |", "|---|---|---|---|"]
    for cat in dict.fromkeys(r["category"] for r in rows):
        rr = [r for r in by["rule"] if r["category"] == cat]
        ar = [r for r in by["agent"] if r["category"] == cat]
        out.append(f"| {cat or '—'} | {len(rr)} | {_mean(rr, 'action_acceptable'):.0%} / {_mean(rr, 'action_preferred'):.0%} "
                   f"| {_mean(ar, 'action_acceptable'):.0%} / {_mean(ar, 'action_preferred'):.0%} |")
    out += ["", "## Agent action per scenario", "", "| Scenario | Category | Preferred | Acceptable | Agent actions (per run) | Agent stable |",
            "|---|---|---|---|---|---|"]
    for sc in dict.fromkeys(r["scenario"] for r in rows):
        ar = [r for r in by["agent"] if r["scenario"] == sc]
        acts = [r["action"] for r in sorted(ar, key=lambda r: r["run"])]
        out.append(f"| {sc} | {ar[0]['category']} | {ar[0]['preferred']} | {ar[0]['acceptable'].replace('|', ', ')} | "
                   f"{', '.join(acts)} | {'yes' if len(set(acts)) == 1 else 'no'} |")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", default=str(ROOT / "eval" / "scenarios.json"))
    ap.add_argument("--llm", choices=["stub", "openai", "custom"], default="stub",
                    help="custom = OpenAI-compatible endpoint from CUSTOM_API_* in .env")
    ap.add_argument("--model", default=None)
    ap.add_argument("--no-embeddings", action="store_true", help="TF-IDF only (faster, offline)")
    ap.add_argument("--repeats", type=int, default=1, help="Agent runs per scenario (LLM output varies)")
    a = ap.parse_args()
    if a.model is None:
        from coursepilot.llm import default_model
        a.model = default_model(a.llm) if a.llm != "stub" else ""
    run(a)
