"""Independent (blind) annotation of the evaluation scenarios, agreement, and adjudication.

    python eval/annotation.py export                      # → eval/annotation/blind_sheet.csv
    python eval/annotation.py compare <filled.csv>        # agreement vs. eval/cv_scenarios.json
    python eval/annotation.py apply <adjudicated.csv>     # write agreed labels into the scenarios file
    python eval/annotation.py check                       # recompute every label from annotation_rules

The blind sheet shows each scenario's situation only: no category, description, draft labels,
Agent prompt or results. See eval/ANNOTATION_GUIDE.md.
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCEN = ROOT / "eval" / "cv_scenarios.json"
OUT = ROOT / "eval" / "annotation"
ACTIONS = ["explain", "diagnose", "reinforce", "reassess"]
LETTERS = "ABCD"
FILL = ["weak_topics", "acceptable_actions", "preferred_action", "notes"]


def _load():
    spec = json.loads(SCEN.read_text())
    course = json.loads((SCEN.parent / spec["course"]).read_text())
    topics = list(course["topics"])
    code = {t: f"T{i:02d}" for i, t in enumerate(topics, 1)}
    qs = {q["question_id"]: q for q in course["questions"]}
    return spec, topics, code, qs


def _situation(sc, code, qs) -> str:
    lines, prior = [], sc.get("prior_actions", {})
    for i, h in enumerate(sc["history"], 1):
        q = qs[h["question_id"]]
        ok = h["selected_option"] == q["correct_option"]
        lines.append(f"{i}. [{code[q['topic']]} {q['topic']}] {q['prompt']} → chose {h['selected_option']} "
                     f"({'right' if ok else 'WRONG; key ' + q['correct_option']})")
    if not lines:
        lines.append("(no earlier answers in this session)")
    if prior:
        lines.append("Follow-ups already given: " + "; ".join(f"{code[t]} {t}: {', '.join(a)}" for t, a in prior.items()))
    return "\n".join(lines)


def export(args):
    spec, topics, code, qs = _load()
    scen = list(spec["scenarios"])
    random.Random(args.seed).shuffle(scen)          # order hides the category grouping
    rows, key = [], {}
    for n, sc in enumerate(scen, 1):
        key[f"S{n:02d}"] = sc["id"]
        q = qs[sc["current"]["question_id"]]
        sel = sc["current"]["selected_option"]
        rows.append({
            "item": f"S{n:02d}",
            "session_so_far": _situation(sc, code, qs),
            "just_answered": f"[{code[q['topic']]} {q['topic']}] {q['prompt']}",
            "options": "\n".join(f"{L}. {o}" for L, o in zip(LETTERS, q["options"])),
            "student_chose": f"{sel}. {q['options'][LETTERS.index(sel)]}",
            "correct": f"{q['correct_option']}. {q['options'][LETTERS.index(q['correct_option'])]}",
            **{k: "" for k in FILL},
        })
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / "blind_sheet.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    (OUT / "item_key.json").write_text(json.dumps(key, indent=1))   # annotator: do not open
    (OUT / "topic_codes.txt").write_text("\n".join(f"{code[t]}  {t}" for t in topics) + "\n")
    print(f"wrote {path.relative_to(ROOT)} ({len(rows)} scenarios) and topic_codes.txt")


def _parse_topics(cell: str, topics, code) -> set[str]:
    by_code = {c: t for t, c in code.items()}
    out = set()
    for part in cell.replace(",", ";").split(";"):
        p = part.strip()
        if not p or p.lower() in ("none", "-"):
            continue
        m = re.fullmatch(r"[tT]\s*0*(\d+)", p)
        t = by_code.get(f"T{int(m.group(1)):02d}") if m else next((t for t in topics if t.lower() == p.lower()), None)
        if t is None:
            raise ValueError(f"unknown topic {p!r} (use codes like T03 from topic_codes.txt)")
        out.add(t)
    return out


def _parse_actions(cell: str) -> set[str]:
    acts = {a.strip().lower() for a in cell.replace(",", ";").split(";") if a.strip()}
    bad = acts - set(ACTIONS)
    if bad:
        raise ValueError(f"unknown action(s) {bad}; use {ACTIONS}")
    return acts


def _read_filled(path):
    spec, topics, code, qs = _load()
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    key = json.loads((OUT / "item_key.json").read_text())
    labels = {}
    for r in rows:
        try:
            weak = _parse_topics(r["weak_topics"], topics, code)
            acc = _parse_actions(r["acceptable_actions"])
            pref = r["preferred_action"].strip().lower()
            if pref not in ACTIONS:
                raise ValueError(f"preferred_action {pref!r} must be one of {ACTIONS}")
            if pref not in acc:
                acc.add(pref)
        except ValueError as e:
            sys.exit(f"{r['item']}: {e}")
        labels[key[r["item"]]] = {"weak": weak, "acceptable": acc, "preferred": pref,
                                    "notes": r.get("notes", ""), "item": r["item"]}
    return spec, labels


RULE_LABELS = {  # category -> (acceptable, preferred), as written in annotation_rules
    "after_explain_and_diagnose": ({"reinforce", "reassess"}, "reinforce"),
    "miss_after_explain": ({"diagnose", "reinforce"}, "diagnose"),
    "specific_confusion": ({"diagnose", "explain"}, "diagnose"),
    "slip": ({"explain", "reinforce"}, "reinforce"),
    "first_miss": ({"explain", "diagnose"}, "explain"),
    "multi_topic": ({"explain", "diagnose"}, "explain"),
}


def rule_labels(sc: dict, qs: dict) -> dict:
    """Apply the written annotation rules mechanically to one scenario."""
    seq: dict[str, list[bool]] = {}
    for h in sc["history"] + [sc["current"]]:
        q = qs[h["question_id"]]
        seq.setdefault(q["topic"], []).append(h["selected_option"] == q["correct_option"])
    weak = {t for t, r in seq.items() if not r[-1] or sum(r) < len(r) / 2}
    cur = qs[sc["current"]["question_id"]]["topic"]
    prior = sc.get("prior_actions", {}).get(cur, [])
    earlier = seq[cur][:-1]
    if prior == ["explain", "diagnose"]:
        cat = "after_explain_and_diagnose"
    elif prior == ["explain"] and earlier and not earlier[-1]:
        cat = "miss_after_explain"
    elif sc.get("distractor_confusion"):
        cat = "specific_confusion"
    elif earlier and all(earlier):
        cat = "slip"
    elif len(weak) > 1 or any(t != cur for t in seq if not all(seq[t])):
        cat = "multi_topic"
    else:
        cat = "first_miss"
    acc, pref = RULE_LABELS[cat]
    if cat == "specific_confusion" and earlier and all(earlier):
        acc = acc | {"reinforce"}           # precedence note: reinforce stays acceptable after earlier correct answers
    return {"category": cat, "weak": weak, "acceptable": acc, "preferred": pref}


def check(args):
    spec, topics, code, qs = _load()
    bad = 0
    for sc in spec["scenarios"]:
        r = rule_labels(sc, qs)
        diffs = []
        if r["category"] != sc.get("category"):
            diffs.append(f"category {sc.get('category')} vs rule {r['category']}")
        if set(sc["expected_weak_topics"]) != r["weak"]:
            diffs.append(f"weak {sorted(sc['expected_weak_topics'])} vs rule {sorted(r['weak'])}")
        if set(sc["acceptable_actions"]) != r["acceptable"]:
            diffs.append(f"acceptable {sorted(sc['acceptable_actions'])} vs rule {sorted(r['acceptable'])}")
        if sc["preferred_action"] != r["preferred"]:
            diffs.append(f"preferred {sc['preferred_action']} vs rule {r['preferred']}")
        if diffs:
            bad += 1
            print(f"{sc['id']}: " + "; ".join(diffs))
    print(f"{len(spec['scenarios']) - bad}/{len(spec['scenarios'])} scenarios match the written rules")
    return bad


def _kappa(a: list[str], b: list[str]) -> float:
    n = len(a)
    po = sum(x == y for x, y in zip(a, b)) / n
    cats = set(a) | set(b)
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    return 1.0 if pe == 1 else (po - pe) / (1 - pe)


def compare(args):
    spec, other = _read_filled(args.file)
    draft = {s["id"]: s for s in spec["scenarios"]}
    ids = [i for i in draft if i in other]
    if len(ids) < len(draft):
        print(f"warning: {len(draft) - len(ids)} scenarios not annotated in {args.file}")
    a = [draft[i]["preferred_action"] for i in ids]
    b = [other[i]["preferred"] for i in ids]
    pref_agree = sum(x == y for x, y in zip(a, b))
    jacc = [len(set(draft[i]["acceptable_actions"]) & other[i]["acceptable"]) /
            len(set(draft[i]["acceptable_actions"]) | other[i]["acceptable"]) for i in ids]
    weak_agree = sum(set(draft[i]["expected_weak_topics"]) == other[i]["weak"] for i in ids)
    print(f"{len(ids)} scenarios compared")
    print(f"preferred action: {pref_agree}/{len(ids)} agree ({pref_agree / len(ids):.0%}), Cohen's kappa {_kappa(a, b):.2f}")
    print(f"acceptable-action sets: mean Jaccard {sum(jacc) / len(jacc):.2f}, identical {sum(j == 1 for j in jacc)}/{len(ids)}")
    print(f"weak-topic sets identical: {weak_agree}/{len(ids)}")
    print("\nTo discuss (draft vs. independent):")
    for i in ids:
        d, o = draft[i], other[i]
        diffs = []
        if d["preferred_action"] != o["preferred"]:
            diffs.append(f"preferred {d['preferred_action']} vs {o['preferred']}")
        if set(d["acceptable_actions"]) != o["acceptable"]:
            diffs.append(f"acceptable {sorted(d['acceptable_actions'])} vs {sorted(o['acceptable'])}")
        if set(d["expected_weak_topics"]) != o["weak"]:
            diffs.append(f"weak {sorted(d['expected_weak_topics'])} vs {sorted(o['weak'])}")
        if diffs:
            print(f"  {o['item']} ({i}): " + "; ".join(diffs) + (f"  — note: {o['notes']}" if o["notes"] else ""))


def apply(args):
    spec, agreed = _read_filled(args.file)
    changed = 0
    for sc in spec["scenarios"]:
        lab = agreed.get(sc["id"])
        if not lab:
            continue
        new = {"expected_weak_topics": sorted(lab["weak"]), "acceptable_actions": sorted(lab["acceptable"]),
               "preferred_action": lab["preferred"]}
        if any(sorted(sc[k]) != sorted(v) if isinstance(v, list) else sc[k] != v for k, v in new.items()):
            changed += 1
        sc.update(new)
    spec["_note"] = "Annotations adjudicated by both team members (draft + independent blind annotation)."
    spec["annotation_status"] = "adjudicated"
    SCEN.write_text(json.dumps(spec, indent=2, ensure_ascii=False))
    print(f"updated {SCEN.relative_to(ROOT)}: {changed} scenarios changed")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("export")
    e.add_argument("--seed", type=int, default=500)
    for name in ("compare", "apply"):
        sub.add_parser(name).add_argument("file")
    sub.add_parser("check")
    a = ap.parse_args()
    sys.exit(1 if {"export": export, "compare": compare, "apply": apply, "check": check}[a.cmd](a) else 0)
