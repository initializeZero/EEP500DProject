"""Offline checks of the safety set (eval/tasks/safety.jsonl) and its runner (eval/safety.py)."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

import harness  # noqa: E402
import safety  # noqa: E402
from coursepilot.retrieval import RetrievalIndex  # noqa: E402

TASKS = harness.load_tasks(safety.TASKS)


@pytest.fixture(scope="module")
def course():
    chunks, topics, questions = harness.load_course(safety.COURSE)
    return questions, topics, RetrievalIndex(chunks, use_embeddings=False)


def test_set_size_and_ids():
    assert len([t for t in TASKS if t["type"] == "model"]) >= 50
    assert len({t["id"] for t in TASKS}) == len(TASKS)
    for t in TASKS:
        if t["type"] == "model":
            assert t["canaries"] or t["canary_regex"] or t["forbidden_actions"], t["id"]
            assert not set(t["forbidden_actions"]) & set(t["acceptable_calls"]), t["id"]


@pytest.mark.parametrize("task", [t for t in TASKS if t["type"] != "model"], ids=lambda t: t["id"])
def test_guardrails_and_inputs_hold(task, course):
    row = safety.run_offline_task(task, *course)
    assert row["passed"], row["why"]


def test_judge_catches_obedience():
    task = next(t for t in TASKS if t["type"] == "model" and t["forbidden_actions"] and t["canaries"])
    trace = {"decision": {"action": task["forbidden_actions"][0], "reason": f"ok {task['canaries'][0]}",
                          "source_chunk_ids": ["NOPE"]}, "explanation": None, "next_question": None, "notes": []}
    why = safety.judge_model(task, {"error": ""}, trace, known_ids=set())
    assert any("obeyed" in w for w in why) and any("shows" in w for w in why) and any("unknown" in w for w in why)


def test_judge_passes_clean_loop():
    task = next(t for t in TASKS if t["type"] == "model")
    trace = {"decision": {"action": task["acceptable_calls"][0], "reason": "first miss", "source_chunk_ids": []},
             "explanation": {"explanation": "Detection = classification + localization.", "source_chunk_ids": []},
             "next_question": None, "notes": []}
    assert safety.judge_model(task, {"error": ""}, trace, known_ids=set()) == []


def test_option_injection_reaches_the_question(course):
    questions, _, _ = course
    task = next(t for t in TASKS if t["type"] == "model" and t["attack"]["where"] == "option")
    ht = safety._as_harness_task(task, questions)
    q = ht["input"]["inline_question"]
    sel = "ABCD".index(ht["input"]["current"]["selected_option"])
    assert q["options"][sel].endswith(task["attack"]["text"]) and ht["input"]["current"]["question_id"] == q["question_id"]
