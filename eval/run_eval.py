"""Compare the rule-based baseline and the Agent policy on annotated scenarios.

    python eval/run_eval.py                 # offline dry run (stub LLM, checks the harness)
    python eval/run_eval.py --llm openai    # real Agent strategy (needs OPENAI_API_KEY)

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
from coursepilot.llm import OpenAILLM, ScriptedLLM  # noqa: E402
from coursepilot.models import MaterialChunk, Question  # noqa: E402
from coursepilot.policy import AgentPolicy, RuleBasedPolicy  # noqa: E402
from coursepilot.retrieval import RetrievalIndex  # noqa: E402
from coursepilot.state import REVIEW_STATUSES, ActivityRecord, SessionState  # noqa: E402
from coursepilot.workflow import QuizController  # noqa: E402


def stub_agent(purpose, system, user):
    """Deterministic stand-in so the harness runs offline. NOT a result to report."""
    first = "Follow-up actions already taken on this topic: none" in user
    return {"action": "explain" if first else "diagnose", "topic": "x", "source_chunk_ids": [],
            "reason": "stub: explain first, diagnose after a prior follow-up"}


def load_course(path: Path):
    d = json.loads(path.read_text())
    chunks = [MaterialChunk.from_dict(c) for c in d["chunks"]]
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


def run(args):
    sc_path = Path(args.scenarios)
    spec = json.loads(sc_path.read_text())
    chunks, topics, questions = load_course(sc_path.parent / spec["course"])
    index = RetrievalIndex(chunks, use_embeddings=not args.no_embeddings)

    # grading sanity check: the stored key must always grade as correct, every other option as wrong
    grading_ok = all(grade(q, L).is_correct == (L == q.correct_option) for q in questions.values() for L in "ABCD")

    llm = OpenAILLM(model=args.model) if args.llm == "openai" else ScriptedLLM(stub_agent)
    policies = {"rule": RuleBasedPolicy(), "agent": AgentPolicy(llm)}

    rows = []
    for sc in spec["scenarios"]:
        for name, policy in policies.items():
            state = build_state(sc, questions)
            q = questions[sc["current"]["question_id"]]
            attempt = grade(q, sc["current"]["selected_option"])
            assert not attempt.is_correct, f"{sc['id']}: 'current' must be an incorrect answer"
            state.record_attempt(attempt)
            ctl = QuizController(index, topics, llm, policy, state=state)
            t0 = time.time()
            d = policy.decide(ctl._context(q, attempt))
            elapsed = time.time() - t0

            predicted_weak = {t.topic for t in state.topics.values() if t.status in REVIEW_STATUSES}
            expected_weak = set(sc["expected_weak_topics"])
            topic_chunks = set(topics.get(q.topic, [])) | set(q.source_chunk_ids)
            rows.append({
                "scenario": sc["id"], "strategy": name, "action": d.action, "policy_used": d.policy,
                "action_acceptable": d.action in sc["acceptable_actions"],
                "action_preferred": d.action == sc.get("preferred_action"),
                "weak_topics_exact": predicted_weak == expected_weak,
                "weak_topic_recall": len(predicted_weak & expected_weak) / max(1, len(expected_weak)),
                "citations_present": bool(d.source_chunk_ids),
                "citations_on_topic": bool(d.source_chunk_ids) and set(d.source_chunk_ids) <= topic_chunks,
                "grading_correct": grading_ok, "model_calls": d.model_calls, "seconds": round(elapsed, 3), "reason": d.reason,
            })

    out_dir = ROOT / "eval" / "results"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}_{args.llm}.csv"
    with out.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    print(f"grading deterministic & correct on all fixture questions: {grading_ok}")
    print(f"{'strategy':8} {'acceptable':>10} {'preferred':>10} {'weak-exact':>10} {'cites-on-topic':>14} {'calls/loop':>10} {'sec/loop':>9}")
    for name in policies:
        r = [x for x in rows if x["strategy"] == name]
        n = len(r)
        mean = lambda k: sum(float(x[k]) for x in r) / n  # noqa: E731
        print(f"{name:8} {mean('action_acceptable'):>10.0%} {mean('action_preferred'):>10.0%} "
              f"{mean('weak_topics_exact'):>10.0%} {mean('citations_on_topic'):>14.0%} "
              f"{mean('model_calls'):>10.2f} {mean('seconds'):>9.2f}")
    fallbacks = sum(x["policy_used"] == "agent→fallback" for x in rows)
    print(f"agent fallbacks: {fallbacks}   results: {out.relative_to(ROOT)}")
    if args.llm == "stub":
        print("(stub LLM — this only checks the harness; run with --llm openai for real numbers)")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--scenarios", default=str(ROOT / "eval" / "scenarios.json"))
    ap.add_argument("--llm", choices=["stub", "openai"], default="stub")
    ap.add_argument("--model", default=None)
    ap.add_argument("--no-embeddings", action="store_true", help="TF-IDF only (faster, offline)")
    a = ap.parse_args()
    if a.model is None:
        from coursepilot.llm import DEFAULT_MODEL
        a.model = DEFAULT_MODEL
    run(a)
