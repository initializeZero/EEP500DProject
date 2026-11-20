"""Build the pool of (question, wrong option) items for independent multi-annotator labelling.

    python eval/builders/build_annotation_pool.py

Writes eval/annotation/agents/:
  pool_key.json            hidden key: item id → course, question, chosen option, calibration label (if any)
  items/batch_<b>_ann<k>.json  what annotator k of batch b sees: the items in its own shuffled order, nothing else

Items:
- every wrong option of up to QUESTIONS_PER_COURSE questions per English course (seeded sample);
- calibration items (`agents/calibration_items.json`): the 58 (question, option) pairs of the retired held-out
  sets 1 and 2, whose labels were written earlier by a single annotator. Annotators cannot tell them apart from the rest.
Courses: the 13 English course fixtures in eval/fixtures/courses/ (the Chinese Java course is excluded; the CV
course is excluded because the Agent prompts were debugged on it).
Questions that are flagged, or whose option text carries its own letter prefix, are excluded.
"""
from __future__ import annotations

import json
import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "eval" / "annotation" / "agents"
COURSES = ["ee348_signals", "ee310_digital", "ee380_microelectronics", "ee364_em", "ee406_power", "ocw_econ",
           "ocw_stats", "ocw_psych", "ocw_chem", "ocw_ling", "ocw_geo", "ocw_music", "ocw_history"]
QUESTIONS_PER_COURSE = 9
N_BATCHES, N_ANNOTATORS, SEED = 3, 3, 2026


def usable(q: dict) -> bool:
    return not q.get("flagged") and not any(re.match(r"^[A-D][.\s]", o) for o in q["options"])


def main():
    rng = random.Random(SEED)
    calib = {}   # earlier single-annotator labels (from the retired held-out sets 1 and 2), saved as calibration items
    for c in json.loads((OUT / "calibration_items.json").read_text()):
        calib[(c["course"], c["question_id"], c["chosen"])] = c["label"]
    by_q = {}
    for slug in COURSES:
        qs = {q["question_id"]: q for q in json.loads((ROOT / "eval" / "fixtures" / "courses" / f"{slug}.json").read_text())["questions"]}
        calib_q = {k[1] for k in calib if k[0] == slug}
        pool = sorted(qid for qid, q in qs.items() if usable(q) and qid not in calib_q)
        chosen = set(rng.sample(pool, min(QUESTIONS_PER_COURSE, len(pool)))) | calib_q
        for qid in sorted(chosen):
            q = qs[qid]
            letters = [L for L in "ABCD" if L != q["correct_option"]] if qid not in calib_q else \
                sorted(k[2] for k in calib if k[0] == slug and k[1] == qid)
            by_q[(slug, qid)] = (q, letters)

    key, questions = {}, list(by_q)
    rng.shuffle(questions)
    batches = {b: [] for b in range(1, N_BATCHES + 1)}
    n = 0
    for i, (slug, qid) in enumerate(questions):
        q, letters = by_q[(slug, qid)]
        b = i % N_BATCHES + 1
        for L in letters:
            n += 1
            iid = f"i{n:04d}"
            key[iid] = {"course": slug, "question_id": qid, "chosen": L, "batch": b,
                        "calibration": calib.get((slug, qid, L), "")}
            batches[b].append({"item_id": iid, "subject": slug.split("_", 1)[1], "topic": q["topic"],
                               "question": q["prompt"], "options": dict(zip("ABCD", q["options"])),
                               "correct": q["correct_option"], "student_chose": L})
    (OUT / "items").mkdir(parents=True, exist_ok=True)
    (OUT / "pool_key.json").write_text(json.dumps(key, indent=1, ensure_ascii=False))
    for b, items in batches.items():
        for k in range(1, N_ANNOTATORS + 1):
            order = list(items)
            random.Random(SEED * 100 + b * 10 + k).shuffle(order)   # each annotator sees its own order
            (OUT / "items" / f"batch_{b}_ann{k}.json").write_text(json.dumps(order, indent=1, ensure_ascii=False))
        print(f"batch {b}: {len(items)} items")
    print(f"{len(key)} items, {sum(bool(v['calibration']) for v in key.values())} calibration")


if __name__ == "__main__":
    main()
