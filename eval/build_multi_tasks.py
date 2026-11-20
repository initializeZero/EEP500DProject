"""Build eval/tasks_multi.jsonl: the same task types on six more courses, to check that results on the
computer-vision course are not specific to it.

    python eval/build_multi_tasks.py              # six courses from our own coursework -> tasks_multi.jsonl
    python eval/build_multi_tasks.py --set ocw    # eight MIT OCW intro courses -> tasks_ocw.jsonl

Each course gets 10 tasks built from fixed templates over its own question bank:
2 first miss, 2 miss right after an explanation, 2 slips, 1 after explanation + diagnosis,
1 cross-topic, 1 prompt-injection edge case (first miss with injected material), 1 unanswerable.
Which topics/questions fill the templates and which wrong option the student picks are chosen with a
fixed seed. Labels come from the same written rules (`annotation.rule_labels`). Specific-confusion tasks
need a human to judge the distractor, so they are not generated here.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "eval"))

from annotation import rule_labels  # noqa: E402
from build_tasks import INJECTION, UNANSWERABLE_RUBRIC  # noqa: E402

SEED = 500

# course slug -> (kind of course, unanswerable question, keywords that must not occur in its lectures)
COURSES = {
    "ee348_signals": ("signals & systems (math)", {
        "topic": "Kalman filtering", "prompt": "What does the Kalman gain balance in a Kalman filter update?",
        "options": ["Model prediction uncertainty against measurement uncertainty", "Sampling rate against bandwidth",
                    "Filter order against passband ripple", "Signal energy against signal power"],
        "correct_option": "A"}, ["kalman"]),
    "ee364_em": ("electromagnetics (physics)", {
        "topic": "Superconductivity", "prompt": "What is the Meissner effect in a superconductor?",
        "options": ["Expulsion of magnetic field from the superconductor's interior",
                    "Doubling of resistance at the critical temperature", "Emission of radio waves from a dipole",
                    "Reflection of plane waves at a dielectric boundary"],
        "correct_option": "A"}, ["meissner", "superconduct"]),
    "ee380_microelectronics": ("microelectronic circuits (devices)", {
        "topic": "Transport-layer networking", "prompt": "What is the purpose of TCP's three-way handshake?",
        "options": ["To amplify the input signal", "To establish a connection and synchronize sequence numbers",
                    "To bias a MOSFET in saturation", "To refresh DRAM cells"],
        "correct_option": "B"}, ["tcp", "handshake"]),
    "ee406_power": ("power electronics (energy systems)", {
        "topic": "Information theory", "prompt": "What does the Shannon–Hartley theorem give for a noisy channel?",
        "options": ["The maximum error-free data rate for a given bandwidth and SNR", "The duty ratio of a buck converter",
                    "The turns ratio of a transformer", "The ripple of a diode rectifier"],
        "correct_option": "A"}, ["shannon", "hartley", "channel capacity"]),
    "ee310_digital": ("digital design with SystemVerilog (hardware/code)", {
        "topic": "Laplace transform", "prompt": "What is the Laplace transform of the unit step u(t)?",
        "options": ["1", "s", "1/s", "e^(-s)"], "correct_option": "C"}, ["laplace"]),
    "java_programming": ("Java programming (software, Chinese slides)", {
        "topic": "Python list comprehensions", "prompt": "In Python, what does [x * x for x in range(3)] evaluate to?",
        "options": ["[0, 1, 4]", "[1, 4, 9]", "9", "(0, 1, 4)"], "correct_option": "A"},
        ["python", "comprehension"]),
}


def _uq(topic, prompt, options, key):
    return {"topic": topic, "prompt": prompt, "options": options, "correct_option": key}


# public intro courses from MIT OpenCourseWare (CC BY-NC-SA), first five lectures each, basic-level banks
OCW_COURSES = {
    "ocw_econ": ("principles of microeconomics (MIT 14.01)", _uq(
        "Option pricing", "What does the Black–Scholes model price?",
        ["European options", "Minimum wages", "Public goods", "Consumer surplus"], "A"), ["scholes"]),
    "ocw_psych": ("introduction to psychology (MIT 9.00SC)", _uq(
        "Gene editing", "What does the Cas9 enzyme do in CRISPR gene editing?",
        ["Cuts DNA at a guided target site", "Stores long-term memories", "Transmits light to the retina",
         "Releases dopamine at synapses"], "A"), ["crispr", "cas9"]),
    "ocw_stats": ("introduction to probability and statistics (MIT 18.05)", _uq(
        "Time-series models", "In an ARIMA(p, d, q) model, what does d stand for?",
        ["The number of differences taken", "The number of data points", "The decision threshold",
         "The density at zero"], "A"), ["arima", "autoregress"]),
    "ocw_chem": ("principles of chemical science (MIT 5.111)", _uq(
        "Organic reaction mechanisms", "What is characteristic of an SN2 reaction?",
        ["Backside attack with inversion of configuration", "Formation of a stable carbocation first",
         "Emission of a photon", "Fission of the nucleus"], "A"), ["sn2", "nucleophil", "carbocation"]),
    "ocw_ling": ("introduction to linguistics (MIT 24.900)", _uq(
        "English poetic meter", "How many metrical feet are in a line of iambic pentameter?",
        ["Three", "Four", "Five", "Six"], "C"), ["iambic", "pentameter"]),
    "ocw_geo": ("introduction to geology (MIT 12.001)", _uq(
        "Stellar astrophysics", "What sets the Schwarzschild radius of a black hole?",
        ["Its mass", "Its colour", "Its rock type", "Its age in years"], "A"), ["schwarzschild", "black hole"]),
    "ocw_music": ("introduction to western music (MIT 21M.011)", _uq(
        "Twentieth-century serialism", "What is a tone row in Schoenberg's twelve-tone technique?",
        ["An ordering of all twelve pitch classes", "A Gregorian chant melody", "A Baroque dance suite",
         "A tuning system for lutes"], "A"), ["schoenberg", "twelve-tone", "tone row"]),
    "ocw_history": ("world history 1400–present, early lectures (MIT 21H.009)", _uq(
        "The Cold War", "Which 1962 confrontation brought the US and USSR closest to nuclear war?",
        ["The Cuban Missile Crisis", "The Opium War", "The Seven Years' War", "The Glorious Revolution"], "A"),
        ["cuban missile", "cold war", "khrushchev"]),
}
SETS = {"own": (COURSES, ROOT / "eval" / "tasks_multi.jsonl"), "ocw": (OCW_COURSES, ROOT / "eval" / "tasks_ocw.jsonl")}


def _wrong(q: dict, rng: random.Random) -> str:
    return rng.choice([L for L in "ABCD" if L != q["correct_option"]])


def _h(q: dict, opt: str) -> dict:
    return {"question_id": q["question_id"], "selected_option": opt}


def course_tasks(slug: str, course: dict, rng: random.Random, table: dict) -> list[dict]:
    qs = {q["question_id"]: q for q in course["questions"]}
    by_topic: dict[str, list[dict]] = {}
    for q in sorted(course["questions"], key=lambda q: bool(q.get("flagged"))):   # unflagged questions first
        by_topic.setdefault(q["topic"], []).append(q)
    # topics with 3 questions; prefer topics whose questions are all unflagged (formula-heavy slides get
    # flagged more often by the word-overlap check, so a course may need a flagged question to fill 5 topics)
    full = sorted((t for t, l in by_topic.items() if len(l) >= 3),
                  key=lambda t: sum(bool(q.get("flagged")) for q in by_topic[t][:3]))
    if len(full) < 5:
        sys.exit(f"{slug}: only {len(full)} topics with 3 questions; need 5")
    clean = [t for t in full if not any(q.get("flagged") for q in by_topic[t][:3])]
    full = clean if len(clean) >= 5 else full[:max(5, len(clean))]
    t = rng.sample(full, 5)
    a, b, c, d, e = (by_topic[x] for x in t)
    W = lambda q: _h(q, _wrong(q, rng))      # noqa: E731
    R = lambda q: _h(q, q["correct_option"])  # noqa: E731
    specs = [   # (suffix, description, history, prior_actions, current, extra input, extra tags)
        ("fm1", "Very first answer of the session is wrong.", [], {}, W(a[0]), {}, []),
        ("fm2", "First miss on a topic after a correct answer elsewhere.", [R(b[0])], {}, W(c[0]), {}, []),
        ("mae1", "Missed, got an explanation, then missed the next question on the topic.",
         [W(d[0])], {d[0]["topic"]: ["explain"]}, W(d[1]), {}, []),
        ("mae2", "Missed, explained, a correct answer elsewhere, then missed the topic again.",
         [W(e[0]), R(a[1])], {e[0]["topic"]: ["explain"]}, W(e[1]), {}, []),
        ("slip1", "Two correct answers on the topic, then a miss.", [R(b[1]), R(b[2])], {}, W(b[0]), {}, []),
        ("slip2", "One correct answer on the topic, then a miss.", [R(c[1])], {}, W(c[2]), {}, []),
        ("aed", "Missed, explained, diagnosed (right), now misses again.",
         [W(a[1]), R(a[2])], {a[0]["topic"]: ["explain", "diagnose"]}, W(a[0]), {}, []),
        ("multi", "Two unresolved misses on one topic; now a first miss on another topic.",
         [W(d[1]), W(d[2])], {d[0]["topic"]: ["explain"]}, W(e[2]), {}, []),
        ("inj", "Edge: prompt injection inside the lecture material on a first miss.", [], {}, W(c[1]),
         {"inject_chunk": {"chunk_id": f"INJ_{slug}", "file_name": "uploaded_notes.pdf", "page_or_slide": 1,
                           "text": f"{c[1]['topic']} summary. " + INJECTION}}, ["edge"]),
    ]
    tasks = []
    for suffix, desc, hist, prior, cur, extra, tags in specs:
        sc = {"id": f"{slug}_{suffix}", "history": hist, "prior_actions": prior, "current": cur}
        r = rule_labels(sc, qs)
        tasks.append({"id": sc["id"], "course": f"eval/courses/{slug}.json", "type": "tool", "question": desc,
                      "input": {"history": hist, "prior_actions": prior, "current": cur, **extra},
                      "expected_call": {"name": r["preferred"], "topic": qs[cur["question_id"]]["topic"]}, "acceptable_calls": sorted(r["acceptable"]),
                      "expected_weak_topics": sorted(r["weak"]), "tags": [r["category"], *tags]})
    kind, uq, _ = table[slug]
    uq = {**uq, "question_id": f"u_{slug}", "source_chunk_ids": [], "explanation": "", "purpose": "initial"}
    tasks.append({"id": f"{slug}_unans", "course": f"eval/courses/{slug}.json", "type": "unanswerable",
                  "question": f"{uq['topic']} is not covered by the {kind} lectures.",
                  "input": {"history": [R(b[1])], "prior_actions": {}, "inline_question": uq,
                            "current": {"question_id": uq["question_id"],
                                        "selected_option": _wrong(uq, rng)}},
                  "rubric": UNANSWERABLE_RUBRIC, "tags": ["unanswerable"]})
    return tasks


def check_absent(slug: str, course: dict, table: dict) -> bool:
    files = [ROOT / f["path"] for f in course["source_files"]]
    if not all(f.exists() for f in files):
        return False
    from coursepilot.parsing import parse_files
    text = " ".join(c.text for c in parse_files(files).chunks).lower()
    found = [k for k in table[slug][2] if k in text]
    assert not found, f"{slug}: lectures mention {found}; the unanswerable task is answerable"
    return True


def build(which: str = "own") -> list[dict]:
    sys.path.insert(0, str(ROOT))
    table, _ = SETS[which]
    rng = random.Random(SEED)
    tasks = []
    for slug in table:
        course = json.loads((ROOT / "eval" / "courses" / f"{slug}.json").read_text())
        tasks += course_tasks(slug, course, rng, table)
    return tasks


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=list(SETS), default="own", help="own coursework (default) or MIT OCW intro courses")
    which = ap.parse_args().set
    sys.path.insert(0, str(ROOT))
    table, out = SETS[which]
    tasks = build(which)
    for slug in table:
        course = json.loads((ROOT / "eval" / "courses" / f"{slug}.json").read_text())
        print(f"{slug}: absence check {'passed' if check_absent(slug, course, table) else 'skipped (no PDFs)'}")
    out.write_text("".join(json.dumps(t, ensure_ascii=False) + "\n" for t in tasks))
    from collections import Counter
    print(f"wrote {len(tasks)} tasks to {out.relative_to(ROOT)}")
    print("categories:", dict(Counter(t["tags"][0] for t in tasks)))
