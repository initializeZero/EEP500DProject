"""Aggregate the independent annotator outputs and build held-out set 3.

    python eval/builders/aggregate_annotations.py            # agreement report + eval/tasks/tasks_heldout3.jsonl

Inputs: eval/annotation/agents/labels/out_batch_<b>_ann<k>.json (3 independent annotators per batch) and pool_key.json.
Outputs:
- eval/annotation/agents/consensus.json: per item, the three labels, the majority label and whether it is unanimous;
- eval/annotation/agents/AGREEMENT.md: Fleiss' kappa per batch and overall, and agreement of the independent
  majority with the earlier single-annotator labels of held-out sets 1 and 2 (calibration items);
- eval/tasks/tasks_heldout3.jsonl: tasks built only from UNANIMOUS, non-calibration items.
  - confusion items → `confusion` (first miss) or `confusion_slip` (after a correct answer on the same topic);
  - plain items     → `control` or `control_slip`, sampled to the same number as the confusion items.
  Each confusion task carries `misconception` (confused concept + keywords, union over annotators) for the
  targeting metric and the simulated-learner evaluation.
"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))
sys.path.insert(0, str(ROOT / "eval" / "builders"))
from annotation import rule_labels  # noqa: E402
from build_annotation_pool import usable  # noqa: E402

AG = ROOT / "eval" / "annotation" / "agents"
OUT = ROOT / "eval" / "tasks" / "tasks_heldout3.jsonl"
LABELS = ("confusion", "plain", "unclear")
SEED = 33


def fleiss(rows: list[list[str]]) -> float:
    n = len(rows[0])
    N = len(rows)
    p_j = {c: sum(r.count(c) for r in rows) / (N * n) for c in LABELS}
    P_i = [(sum(r.count(c) ** 2 for c in LABELS) - n) / (n * (n - 1)) for r in rows]
    Pbar, Pe = sum(P_i) / N, sum(v * v for v in p_j.values())
    return (Pbar - Pe) / (1 - Pe) if Pe < 1 else 1.0


def load():
    key = json.loads((AG / "pool_key.json").read_text())
    labels: dict[str, list[dict]] = {i: [] for i in key}
    for f in sorted(AG.glob("labels/out_batch_*_ann*.json")):
        for a in json.loads(f.read_text()):
            if a.get("item_id") in labels:
                a["_annotator"] = f.stem
                labels[a["item_id"]].append(a)
    return key, labels


def main():
    key, labels = load()
    complete = {i: v for i, v in labels.items() if len(v) == 3}
    rep = ["# Independent annotation: agreement", "",
           f"{len(key)} items in the pool; {len(complete)} labelled by all 3 annotators of their batch.", "",
           "Annotators: 9 independent Claude Code subagents (3 per batch), each with its own item order, the written "
           "guideline (GUIDELINE.md) and no access to other annotations, the key, the Agent's prompts or outputs. "
           "The Agent under test uses a different model family (OpenAI).", "",
           "| Batch | Items | Fleiss' κ | Unanimous | Majority confusion / plain / unclear |", "|---|---|---|---|---|"]
    cons = {}
    for i, v in complete.items():
        ls = [a["label"] if a["label"] in LABELS else "unclear" for a in v]
        top, cnt = Counter(ls).most_common(1)[0]
        cons[i] = {"labels": ls, "majority": top if cnt >= 2 else "unclear", "unanimous": cnt == 3, **key[i]}
    for b in sorted({k["batch"] for k in key.values()}) + ["all"]:
        ids = [i for i in complete if b == "all" or key[i]["batch"] == b]
        rows = [cons[i]["labels"] for i in ids]
        maj = Counter(cons[i]["majority"] for i in ids)
        rep.append(f"| {b} | {len(ids)} | {fleiss(rows):.2f} | {sum(cons[i]['unanimous'] for i in ids)} "
                   f"({sum(cons[i]['unanimous'] for i in ids) / len(ids):.0%}) | "
                   f"{maj['confusion']} / {maj['plain']} / {maj['unclear']} |")
    cal = [i for i in complete if key[i]["calibration"]]
    agree = sum(cons[i]["majority"] == key[i]["calibration"] for i in cal)
    rep += ["", "## Calibration: earlier single-annotator labels (held-out sets 1 and 2) vs. the independent majority", "",
            f"Agreement: **{agree}/{len(cal)} ({agree / len(cal):.0%})**.", "",
            "| Earlier label | Independent majority: confusion | plain | unclear |", "|---|---|---|---|"]
    for lab in ("confusion", "plain"):
        c = Counter(cons[i]["majority"] for i in cal if key[i]["calibration"] == lab)
        rep.append(f"| {lab} | {c['confusion']} | {c['plain']} | {c['unclear']} |")
    dis = [i for i in cal if cons[i]["majority"] != key[i]["calibration"]]
    if dis:
        rep += ["", "Disagreements:", ""]
        for i in dis:
            notes = "; ".join(a.get("note", "") for a in complete[i])
            rep.append(f"- {key[i]['course']} {key[i]['question_id']} option {key[i]['chosen']}: earlier "
                       f"{key[i]['calibration']}, independent {cons[i]['labels']} — {notes[:200]}")
    (AG / "consensus.json").write_text(json.dumps(cons, indent=1, ensure_ascii=False))

    # ---------------- held-out set 3: unanimous, non-calibration items
    rng = random.Random(SEED)
    pick = {"confusion": [], "plain": []}
    for i, c in sorted(cons.items()):
        if c["unanimous"] and not c["calibration"] and c["majority"] in pick:
            pick[c["majority"]].append(i)
    n = min(len(pick["confusion"]), len(pick["plain"]))
    chosen = rng.sample(pick["confusion"], n) + rng.sample(pick["plain"], n)
    tasks, courses = [], {}
    for k, i in enumerate(sorted(chosen)):
        c = cons[i]
        slug, qid, opt = c["course"], c["question_id"], c["chosen"]
        qs = courses.setdefault(slug, {q["question_id"]: q for q in json.loads(
            (ROOT / "eval" / "fixtures" / "courses" / f"{slug}.json").read_text())["questions"]})
        q = qs[qid]
        same = [x for x in qs.values() if x["topic"] == q["topic"] and x["question_id"] != qid and usable(x)]
        other = [x for x in qs.values() if x["topic"] != q["topic"] and usable(x)]
        slip = bool(same) and k % 3 == 0   # one in three tasks follows a correct answer on the same topic
        prev = (same if slip else other)[0]
        history = [{"question_id": prev["question_id"], "selected_option": prev["correct_option"]}]
        is_conf = c["majority"] == "confusion"
        mis = None
        if is_conf:
            votes = complete[i]
            names = Counter(a.get("confused_with", "").strip() for a in votes if a.get("confused_with"))
            mis = {"confused_with": names.most_common(1)[0][0] if names else "",
                   "asked_terms": sorted({t for a in votes for t in a.get("asked_terms", [])}),
                   "confused_terms": sorted({t for a in votes for t in a.get("confused_terms", [])})}
        sc = {"id": i, "history": history, "prior_actions": {}, "current": {"question_id": qid, "selected_option": opt},
              "distractor_confusion": (f"{', '.join(mis['asked_terms'])} vs. {mis['confused_with']}" if mis else None)}
        r = rule_labels(sc, qs)
        group = ("confusion" if is_conf else "control") + ("_slip" if slip else "")
        t = {"id": f"x_{i}", "course": f"eval/fixtures/courses/{slug}.json", "type": "tool",
             "question": f"{'Confusion' if is_conf else 'Plain mistake'} ({'after a correct answer on the topic' if slip else 'first miss'}).",
             "input": {"history": history, "prior_actions": {}, "current": sc["current"]},
             "expected_call": {"name": r["preferred"], "topic": q["topic"]}, "acceptable_calls": sorted(r["acceptable"]),
             "expected_weak_topics": sorted(r["weak"]), "distractor_confusion": sc["distractor_confusion"],
             "tags": [group, r["category"]], "annotation_labels": c["labels"]}
        if mis:
            t["misconception"] = mis
            if mis["asked_terms"] and mis["confused_terms"]:
                t["confusion_terms"] = [mis["asked_terms"], mis["confused_terms"]]
        tasks.append(t)
    OUT.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in tasks))
    g = Counter(t["tags"][0] for t in tasks)
    rep += ["", "## Held-out set 3", "",
            f"{len(tasks)} tasks from unanimous, non-calibration items ({len(pick['confusion'])} unanimous confusion and "
            f"{len(pick['plain'])} unanimous plain available; balanced to {n} each), "
            f"{len({t['course'] for t in tasks})} courses. Groups: {dict(g)}."]
    rep += cv_relabel()
    (AG / "AGREEMENT.md").write_text("\n".join(rep) + "\n")
    print("\n".join(rep))


def cv_relabel() -> list[str]:
    """Independent re-annotation of the CV task set's wrong answers (3 annotators) → cv_consensus.json.

    The CV tasks' original confusion labels were written by the task authors only for tasks designed as confusion
    scenarios; first-miss and slip tasks were never checked. build_tasks.py now takes every confusion label from
    this consensus (majority of 3)."""
    key = json.loads((AG / "cv_key.json").read_text())
    outs = [json.loads(f.read_text()) for f in sorted(AG.glob("labels/out_cv_ann*.json"))]
    if len(outs) < 3:
        return []
    by = {i: [] for i in key}
    for o in outs:
        for a in o:
            if a.get("item_id") in by:
                by[a["item_id"]].append(a)
    rows, cons = [], {}
    for i, votes in by.items():
        ls = [a["label"] if a["label"] in LABELS else "unclear" for a in votes]
        top, cnt = Counter(ls).most_common(1)[0]
        names = Counter(a.get("confused_with", "").strip() for a in votes if a["label"] == "confusion" and a.get("confused_with"))
        cons[f"{key[i]['question_id']}|{key[i]['chosen']}"] = {
            "labels": ls, "majority": top if cnt >= 2 else "unclear", "unanimous": cnt == 3,
            "confused_with": names.most_common(1)[0][0] if names else "",
            "asked_terms": sorted({t for a in votes if a["label"] == "confusion" for t in a.get("asked_terms", [])}),
            "confused_terms": sorted({t for a in votes if a["label"] == "confusion" for t in a.get("confused_terms", [])})}
        rows.append(ls)
    (AG / "cv_consensus.json").write_text(json.dumps(cons, indent=1, ensure_ascii=False))
    maj = Counter(c["majority"] for c in cons.values())
    return ["", "## CV task set: independent re-annotation", "",
            f"{len(cons)} distinct (question, chosen option) pairs of eval/tasks/tasks.jsonl, 3 independent annotators "
            f"(Fleiss' κ = {fleiss(rows):.2f}, unanimous {sum(c['unanimous'] for c in cons.values())}/{len(cons)}). "
            f"Majority: {maj['confusion']} confusion, {maj['plain']} plain, {maj['unclear']} unclear. "
            "build_tasks.py takes every task's confusion label from this majority."]


if __name__ == "__main__":
    main()
