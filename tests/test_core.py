import pytest

from coursepilot.generation import extract_topics, validate_question
from coursepilot.grading import grade
from coursepilot.llm import ScriptedLLM, parse_json
from coursepilot.models import Attempt, Question
from coursepilot.parsing import ParseError, parse_file, parse_files
from coursepilot.policy import AgentPolicy, PolicyContext, RuleBasedPolicy
from coursepilot.prompts import format_chunks
from coursepilot.state import topic_status
from coursepilot.workflow import QuizController


# ---------------------------------------------------------------- parsing
def test_pdf_pages_and_empty_page_skipped(sample_pdf):
    chunks, empty = parse_file(sample_pdf)
    assert [c.page_or_slide for c in chunks] == [1, 3]
    assert empty == [2]
    assert chunks[0].citation == "lecture1.pdf, p. 1"


def test_pptx_slides(sample_pptx):
    chunks, _ = parse_file(sample_pptx)
    assert [c.page_or_slide for c in chunks] == [1, 2]
    assert chunks[1].kind == "slide" and "Recall" in chunks[1].text
    assert chunks[1].citation == "lecture2.pptx, slide 2"


def test_parse_errors(tmp_path, sample_pdf):
    bad = tmp_path / "notes.txt"
    bad.write_text("hello")
    rep = parse_files([sample_pdf, bad])
    assert "notes.txt" in rep.errors and rep.chunks
    with pytest.raises(ParseError):
        parse_files([sample_pdf] * 6)


# ---------------------------------------------------------------- grading
def _q(**kw):
    base = dict(question_id="q1", topic="T", prompt="p", options=["a", "b", "c", "d"], correct_option="C",
                explanation="", source_chunk_ids=["L1_p4"])
    base.update(kw)
    return Question(**base)


def test_grading_is_deterministic():
    q = _q()
    assert grade(q, "c").is_correct and not grade(q, "A").is_correct
    assert grade(q, "A") .correct_option == "C"
    with pytest.raises(ValueError):
        grade(q, "E")


# ---------------------------------------------------------------- topic status
def _a(ok, qid="q"):
    return Attempt(question_id=qid, topic="T", selected_option="A", correct_option="A" if ok else "B", is_correct=ok)


@pytest.mark.parametrize("seq,status", [
    ([], "not seen"), ([True], "insufficient evidence"), ([False], "review recommended"),
    ([False, False], "needs practice"), ([False, True, True], "possibly mastered"), ([True, False], "review recommended"),
])
def test_topic_status(seq, status):
    assert topic_status([_a(x) for x in seq])[0] == status


# ---------------------------------------------------------------- generation validation
def test_validate_question(index):
    ok = {"prompt": "?", "options": ["slow", "overshoot and diverge", "zero", "none"], "correct_option": "b",
          "source_chunk_ids": ["L1_p4"]}
    clean, flag = validate_question(ok, {"L1_p4"}, index.by_id)
    assert clean["correct_option"] == "B" and flag == ""
    assert validate_question({**ok, "options": ["a", "b", "c"]}, {"L1_p4"}, index.by_id)[0] is None
    _, flag = validate_question({**ok, "source_chunk_ids": ["made_up"]}, {"L1_p4"}, index.by_id)
    assert "no valid source" in flag
    _, flag = validate_question({**ok, "options": ["slow", "quantum entanglement", "zero", "none"]}, {"L1_p4"}, index.by_id)
    assert "overlap" in flag


def test_extract_topics_drops_unknown_ids(course):
    llm = ScriptedLLM([{"topics": [{"topic": "GD", "chunk_ids": ["L1_p3", "bogus"]}, {"topic": "Empty", "chunk_ids": ["x"]}]}])
    assert extract_topics(course[0], llm) == {"GD": ["L1_p3"]}


def test_untrusted_text_is_wrapped(course):
    s = format_chunks(course[0][:1])
    assert s.startswith("<lecture_material>") and s.endswith("</lecture_material>")


def test_parse_json_tolerates_fences():
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('Sure: {"a": 2}') == {"a": 2}


# ---------------------------------------------------------------- policies
def _ctx(index):
    q = _q(topic="Gradient descent", correct_option="B")
    a = grade(q, "A")
    return PolicyContext(question=q, attempt=a, topic_history=(a,), prior_actions=(),
                         retrieved=tuple(index.get(["L1_p3", "L1_p4"])))


def test_rule_policy_always_explains(index):
    assert RuleBasedPolicy().decide(_ctx(index)).action == "explain"


def test_agent_valid_output(index):
    llm = ScriptedLLM([{"action": "diagnose", "topic": "SOMETHING ELSE", "source_chunk_ids": ["L1_p3"], "reason": "r"}])
    d = AgentPolicy(llm).decide(_ctx(index))
    assert (d.action, d.policy, d.topic, d.model_calls) == ("diagnose", "agent", "Gradient descent", 1)


@pytest.mark.parametrize("bad", [
    {"action": "delete_history", "source_chunk_ids": []},
    {"action": "explain", "source_chunk_ids": ["L3_p2"]},   # not in retrieved material
    "this is not json",
])
def test_agent_falls_back_on_invalid_output(index, bad):
    d = AgentPolicy(ScriptedLLM([bad])).decide(_ctx(index))
    assert d.policy == "agent→fallback" and d.action == "explain"


# ---------------------------------------------------------------- full workflow (offline)
def test_full_practice_loop(course, index, fake_llm):
    chunks, _, _ = course
    topics = extract_topics(chunks, fake_llm)
    ctl = QuizController(index, topics, fake_llm, AgentPolicy(fake_llm), n_initial=2)
    assert len(ctl.start()) == 2

    q = ctl.current()
    assert q.topic == "Gradient descent"
    def right():
        return ctl.current().correct_option

    def wrong():
        return next(L for L in "ABCD" if L != ctl.current().correct_option)

    fb = ctl.answer(wrong())
    assert fb.decision.action == "explain" and fb.explanation["supported"]
    assert fb.next_question.purpose == "reinforcement"

    fb = ctl.answer(right())                                 # reinforcement right → reassessment queued
    assert fb.next_question.purpose == "reassessment"
    ctl.answer(right())                                      # reassessment right
    ctl.answer(right())                                      # precision/recall right
    assert ctl.finished

    s = ctl.summary()
    assert s["questions_answered"] == 4 and s["correct"] == 3
    gd = next(t for t in s["topics"] if t["topic"] == "Gradient descent")
    assert gd["status"] == "possibly mastered"
    assert [a["action"] for a in s["activities"]] == ["explain", "reassess"]
    assert s["model_calls_by_purpose"]["agent_decision"] == 1


# ---------------------------------------------------------------- follow-up focus / topic coverage
def test_followup_material_is_anchored_to_missed_question(index):
    from coursepilot.generation import select_chunks
    missed = _q(topic="Gradient descent", prompt="What happens if the learning rate is too large?",
                options=["slow", "overshoot and diverge", "zero", "none"], correct_option="B", source_chunk_ids=["L1_p4"])
    chunks = select_chunks("Gradient descent", ["L1_p3", "L1_p4", "L1_p5"], index, anchor=missed, max_chunks=2)
    assert chunks[0].chunk_id == "L1_p4" and len(chunks) == 2


def test_initial_topics_prefer_substantial_topics(index, fake_llm):
    topics = {"Intro": ["a"], "Big1": ["a", "b", "c"], "Small": ["a"], "Big2": ["a", "b"]}
    ctl = QuizController(index, topics, fake_llm, RuleBasedPolicy(), n_initial=2)
    assert ctl.initial_topics() == ["Big1", "Big2"]


# ---------------------------------------------------------------- weak topics / option shuffle
def test_rule_weak_topics_from_session_record():
    from coursepilot.state import rule_weak_topics
    rec = {"A": [False], "B": [False, True], "C": [True, True], "D": [False, False]}
    assert rule_weak_topics(rec) == ["A", "B", "D"]   # rule flags B (mixed) — the Agent may judge it recovered


def test_agent_weak_topics_are_filtered_to_attempted_topics(index):
    from dataclasses import replace
    ctx = replace(_ctx(index), session_record={"Gradient descent": [False], "Other": [False, True]})
    llm = ScriptedLLM([{"action": "explain", "source_chunk_ids": [], "reason": "r",
                        "weak_topics": ["Gradient descent", "Made up topic", "Gradient descent"]}])
    d = AgentPolicy(llm).decide(ctx)
    assert d.policy == "agent" and d.weak_topics == ["Gradient descent"]
    assert RuleBasedPolicy().decide(ctx).weak_topics == ["Gradient descent", "Other"]


def test_shuffle_options_keeps_key_and_skips_positional():
    from coursepilot.generation import shuffle_options
    clean = {"options": ["right", "w1", "w2", "w3"], "correct_option": "A"}
    keys = set()
    for seed in range(40):
        out = shuffle_options(clean, str(seed))
        assert out["options"][ord(out["correct_option"]) - 65] == "right"
        keys.add(out["correct_option"])
    assert keys == {"A", "B", "C", "D"}
    assert shuffle_options(clean, "x") == shuffle_options(clean, "x")       # reproducible
    pos = {"options": ["a", "b", "Both A and B", "None of the above"], "correct_option": "C"}
    assert shuffle_options(pos, "1") == pos


def test_json_call_retries_once_on_non_json():
    llm = ScriptedLLM(["* **Answer:** 51\n\nWant to explore further?", {"answer": 51}])
    assert llm.json_call("s", "u", purpose="probe") == {"answer": 51}
    assert llm.meter.calls == 2 and llm.meter.by_purpose == {"probe": 1, "probe:json_retry": 1}
    assert "not a valid JSON object" in llm.log[1][1]
    with pytest.raises(Exception):
        ScriptedLLM(["nope", "still nope"]).json_call("s", "u")      # gives up after one retry
