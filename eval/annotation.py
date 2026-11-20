"""The written annotation rules, applied mechanically.

    python eval/annotation.py check      # recompute every label of eval/tasks/cv_scenarios.json from the rules

`rule_labels(scenario, questions)` turns a situation (answer history, follow-ups already given, the current wrong
answer and, if annotated, the specific confusion its chosen option reveals) into a category, the weak topics,
the acceptable actions and the preferred action. Every task builder uses it, so all labels follow one rule set.
Which wrong options reveal a confusion is decided by independent annotators (eval/annotation/agents/).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCEN = ROOT / "eval" / "tasks" / "cv_scenarios.json"


def _load():
    spec = json.loads(SCEN.read_text())
    course = json.loads((ROOT / "eval" / "fixtures" / spec["course"]).read_text())
    return spec, {q["question_id"]: q for q in course["questions"]}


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
    spec, qs = _load()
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


if __name__ == "__main__":
    if sys.argv[1:] != ["check"]:
        sys.exit("usage: python eval/annotation.py check")
    sys.exit(1 if check(None) else 0)
