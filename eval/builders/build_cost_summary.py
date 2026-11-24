"""Collect cost and accuracy from finished evaluation runs into eval/reports/cost_summary.json (read by the Agent Lab).

    python eval/builders/build_cost_summary.py

eval/results/ is gitignored; this summary is small and committed, so the app can show the numbers without the
raw runs. Which run feeds which strategy is listed in RUNS below (edit it after new runs).
Per-purpose tokens come from the CSV column `tokens_by_purpose` when present, else from the run's traces.
"""
from __future__ import annotations

import csv
import json
import sys
import time
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))
from stats import bootstrap_ci, paired_diff_ci, per_task  # noqa: E402
RES = ROOT / "eval" / "results"
OUT = ROOT / "eval" / "reports" / "cost_summary.json"

LABELS = {"rule": "Always explain", "history": "History rule", "llm_tutor": "Pure-LLM tutor",
          "agent": "Single-call Agent", "hybrid": "Hybrid Agent",
          "hybrid_noverify": "Hybrid − verifier", "hybrid_noprobe": "Hybrid − probe", "hybrid_nocount": "Hybrid − count stage",
          "hybrid_nomemory": "Hybrid − memory", "hybrid_cache": "Hybrid Agent + class cache"}
KIND = {"rule": "rule", "history": "rule", "llm_tutor": "llm", "agent": "llm", "hybrid": "agent",
        "hybrid_noverify": "ablation", "hybrid_noprobe": "ablation", "hybrid_nocount": "ablation",
        "hybrid_nomemory": "ablation", "hybrid_cache": "agent"}

# dataset → list of (csv stem, strategy in that csv, strategy key to report it as)
RUNS = {
    "heldout3": {"label": "Held-out set 3 · 228 tasks · 13 courses · independent labels", "runs": [
        ("20261119-212422_tasks_heldout3_openai", "rule", "rule"),
        ("20261119-212422_tasks_heldout3_openai", "history", "history"),
        ("20261119-232612_tasks_heldout3_openai", "llm_tutor", "llm_tutor"),
        ("20261119-212422_tasks_heldout3_openai", "agent", "agent"),
        ("20261119-233314_tasks_heldout3_openai", "hybrid_noverify", "hybrid_noverify"),
        ("20261119-233314_tasks_heldout3_openai", "hybrid_noprobe", "hybrid_noprobe"),
        ("20261120-000940_tasks_heldout3_openai", "hybrid", "hybrid"),
    ]},
    "cv": {"label": "CV course · 50 tasks · labels from independent re-annotation", "runs": [
        ("20261119-200015_tasks_openai_regraded", "rule", "rule"),
        ("20261119-200015_tasks_openai_regraded", "history", "history"),
        ("20261119-233512_tasks_openai_regraded", "llm_tutor", "llm_tutor"),
        ("20261119-201309_tasks_openai_regraded", "agent", "agent"),
        ("20261119-233603_tasks_openai_regraded", "hybrid_nocount", "hybrid_nocount"),
        ("20261120-000346_tasks_openai_regraded", "hybrid", "hybrid"),
    ]},
}
CLASS_SIM = "20261120-003923_tasks_heldout3_openai_classsim"
SIM_LEARNERS = "20261120-005505_simlearners_tasks_heldout3_openai"


def slide_ok(r: dict) -> bool:
    return (r["preferred"] == "True") if r["type"] == "tool" else (r["correct"] == "True")


def purpose_tokens(stem: str, strategy: str, rows: list[dict]) -> dict[str, float]:
    n = len(rows)
    agg: dict[str, float] = defaultdict(float)
    if rows and rows[0].get("tokens_by_purpose"):
        for r in rows:
            for p, t in json.loads(r["tokens_by_purpose"] or "{}").items():
                agg[_group(p)] += t
    else:
        tr = RES / f"{stem}_traces.jsonl"
        if tr.exists():
            for line in tr.open():
                t = json.loads(line)
                if t["strategy"] == strategy:
                    for c in t["calls"]:
                        agg[_group(c["purpose"])] += c.get("tokens_in", 0) + c.get("tokens_out", 0)
    return {k: round(v / n) for k, v in sorted(agg.items(), key=lambda kv: -kv[1])} if n else {}


def _group(purpose: str) -> str:
    return {"question:reinforcement": "write question", "question:diagnostic": "write question",
            "question:reassessment": "write question", "explain": "write explanation",
            "misconception_check": "read the wrong answer", "verify_confusion": "verify claim",
            "verify_and_probe": "verify claim + write probe", "agent_decision": "decide (one call)",
            "llm_tutor": "decide + write everything (one call)"}.get(purpose, purpose)


def strategy_stats(stem, strategy, key):
    path = RES / f"{stem}.csv"
    rows = [r for r in csv.DictReader(path.open()) if r["strategy"] == strategy]
    if not rows:
        raise SystemExit(f"{stem}: no rows for {strategy}")
    n = len(rows)
    ok = sum(slide_ok(r) for r in rows)
    tok = sum(int(r["tokens"]) for r in rows)
    zero = [str(r.get("decision_calls")) == "0" for r in rows if r.get("decision_calls") not in (None, "")]
    if not zero and strategy in ("rule", "history"):
        zero = [True] * n
    pt = per_task(rows, slide_ok)
    m, lo, hi = bootstrap_ci(list(pt.values()))
    return {"key": key, "label": LABELS[key], "kind": KIND[key], "loops": n, "accuracy_ci": [round(lo, 4), round(hi, 4)],
            "_per_task": pt,
            "runs": len({r["run"] for r in rows}), "accuracy": round(ok / n, 4),
            "acceptable": round(sum(r["correct"] == "True" for r in rows) / n, 4),
            "tokens": round(tok / n), "calls": round(sum(int(r["turns"]) for r in rows) / n, 2),
            "tokens_per_correct": round(tok / max(ok, 1)),
            "zero_call_decisions": round(sum(zero) / len(zero), 4) if zero else None,
            "by_purpose": purpose_tokens(stem, strategy, rows), "source": stem}


def main():
    out = {"generated": time.strftime("%Y-%m-%d %H:%M"), "datasets": {}, "class_sim": None, "sim_learners": None}
    for ds, spec in RUNS.items():
        if spec["runs"]:
            sts = [strategy_stats(*r) for r in spec["runs"]]
            ref = next(x for x in sts if x["key"] == "hybrid")["_per_task"]
            for x in sts:   # paired by task: Hybrid Agent minus this strategy, with a bootstrap CI
                if x["key"] != "hybrid":
                    d, lo, hi = paired_diff_ci(ref, x["_per_task"])
                    x["hybrid_minus"] = {"diff": round(d, 4), "ci": [round(lo, 4), round(hi, 4)]}
            for x in sts:
                x.pop("_per_task")
            out["datasets"][ds] = {"label": spec["label"], "strategies": sts}
    if CLASS_SIM:
        rows = list(csv.DictReader((RES / f"{CLASS_SIM}.csv").open()))
        curve = defaultdict(list)
        for r in rows:
            curve[(r["strategy"], int(r["student"]))].append(int(r["tokens"]))
        acc = defaultdict(list)
        for r in rows:
            acc[r["strategy"]].append(r["preferred"] == "True")
        out["class_sim"] = {
            "students": max(k for _, k in curve), "tasks": len({r["id"] for r in rows}), "source": CLASS_SIM,
            "curve": [{"strategy": s, "label": LABELS[s], "student": k, "tokens": round(sum(v) / len(v))}
                      for (s, k), v in sorted(curve.items())],
            "accuracy": {s: round(sum(v) / len(v), 4) for s, v in acc.items()},
            "mean_tokens": {s: round(sum(int(r["tokens"]) for r in rows if r["strategy"] == s) /
                                     sum(r["strategy"] == s for r in rows)) for s in acc},
            "mean_tokens_ci": {s: [round(v) for v in bootstrap_ci(list(per_task(
                [r for r in rows if r["strategy"] == s], lambda r: int(r["tokens"])).values()))[1:]] for s in acc},
            "later_students_tokens_ci": {s: [round(v) for v in bootstrap_ci(list(per_task(
                [r for r in rows if r["strategy"] == s and int(r["student"]) > 1], lambda r: int(r["tokens"])).values()))] for s in acc}}
    if SIM_LEARNERS:
        rows = list(csv.DictReader((RES / f"{SIM_LEARNERS}.csv").open()))
        res = []
        for s in dict.fromkeys(r["strategy"] for r in rows):
            rs = [r for r in rows if r["strategy"] == s]
            def wrong(kind):
                xs = [r["q2_wrong"] == "True" for r in rs if r["learner"] == kind and r["q2"] == "True"]
                return sum(xs) / len(xs) if xs else 0.0
            rem = [r["remediation_targets"] == "True" for r in rs if r["learner"] == "misconception" and r["remediation_targets"] != ""]
            mis = per_task([r for r in rs if r["learner"] == "misconception" and r["q2"] == "True"], lambda r: r["q2_wrong"] == "True")
            slp = per_task([r for r in rs if r["learner"] == "slip" and r["q2"] == "True"], lambda r: r["q2_wrong"] == "True")
            _, dlo, dhi = paired_diff_ci(mis, slp)
            _, llo, lhi = bootstrap_ci(list(per_task(rs, lambda r: r["belief_correct"] == "True").values()))
            res.append({"strategy": s, "label": LABELS.get(s, s), "diagnostic_power": round(wrong("misconception") - wrong("slip"), 4),
                        "diagnostic_power_ci": [round(dlo, 4), round(dhi, 4)], "learner_model_ci": [round(llo, 4), round(lhi, 4)],
                        "learner_model": round(sum(r["belief_correct"] == "True" for r in rs) / len(rs), 4),
                        "remediation": round(sum(rem) / len(rem), 4) if rem else 0.0,
                        "tokens": round(sum(int(r.get("tokens") or 0) for r in rs) / len(rs)),
                        "calls": round(sum(int(r["calls"]) for r in rs) / len(rs), 2)})
        out["sim_learners"] = {"episodes": len(rows), "source": SIM_LEARNERS, "strategies": res}
    if OUT.exists():   # the report card is built separately (build_report_card.py); keep it
        card = json.loads(OUT.read_text()).get("report_card")
        if card:
            out["report_card"] = card
    OUT.write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print(json.dumps({k: (list(v) if isinstance(v, dict) else v) for k, v in out.items() if k != "generated"}, default=str)[:600])


if __name__ == "__main__":
    main()
