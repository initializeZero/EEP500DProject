"""Human audit of generated content: are answer keys right, and are questions/explanations
supported by the cited lecture pages?

    python eval/builders/audit.py make  [--fixture eval/fixtures/cv_course.json] [--explanations 11]
    python eval/builders/audit.py score eval/audit/<file>.csv

`make` writes a CSV (lecture excerpts included, so it lives in the gitignored eval/audit/).
Reviewers fill the columns key_correct / supported (y / n / ?) and notes, without looking at
which strategy produced anything. `score` prints the proportions for the report.
"""
from __future__ import annotations

import argparse
import csv
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "eval"))
sys.path.insert(0, str(ROOT / "eval" / "builders"))

from harness import load_course  # noqa: E402

from coursepilot.generation import explain  # noqa: E402
from coursepilot.llm import OpenAILLM  # noqa: E402
from coursepilot.models import OPTION_LETTERS  # noqa: E402
from coursepilot.retrieval import RetrievalIndex  # noqa: E402

OUT = ROOT / "eval" / "audit"
FIELDS = ["item_id", "kind", "topic", "question", "options", "key", "content_to_check", "cited_pages", "cited_text",
          "auto_flag", "key_correct", "supported", "notes"]


def make(args):
    chunks, topics, questions = load_course(Path(args.fixture))
    index = RetrievalIndex(chunks, use_embeddings=False)
    by_id = index.by_id

    def cited(ids):
        return "; ".join(by_id[i].citation for i in ids if i in by_id), "\n---\n".join(by_id[i].text for i in ids if i in by_id)

    rows = []
    for q in questions.values():
        pages, text = cited(q.source_chunk_ids)
        rows.append({"item_id": q.question_id, "kind": "question", "topic": q.topic, "question": q.prompt,
                     "options": "\n".join(f"{L}. {o}" for L, o in zip(OPTION_LETTERS, q.options)),
                     "key": f"{q.correct_option}. {q.options[OPTION_LETTERS.index(q.correct_option)]}",
                     "content_to_check": q.explanation, "cited_pages": pages, "cited_text": text,
                     "auto_flag": q.flag_reason})
    if args.explanations:
        llm = OpenAILLM()
        seen_topics, picked = set(), []
        for q in questions.values():              # one explanation per topic, up to N
            if q.topic not in seen_topics and not q.flagged:
                seen_topics.add(q.topic)
                picked.append(q)
        for q in picked[:args.explanations]:
            e = explain(q.topic, q, index, llm)
            pages, text = cited(e["source_chunk_ids"])
            rows.append({"item_id": f"exp_{q.question_id}", "kind": "explanation", "topic": q.topic, "question": q.prompt,
                         "options": "", "key": f"{q.correct_option}. {q.options[OPTION_LETTERS.index(q.correct_option)]}",
                         "content_to_check": e["explanation"], "cited_pages": pages, "cited_text": text,
                         "auto_flag": "" if e["supported"] else "model said: materials insufficient"})
        print(f"{len(picked[:args.explanations])} explanations generated ({llm.meter.calls} calls)")
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{time.strftime('%Y%m%d-%H%M%S')}_{Path(args.fixture).stem}_audit.csv"
    with path.open("w", newline="", encoding="utf-8-sig") as f:   # BOM so Excel/Numbers read UTF-8
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {path.relative_to(ROOT)} ({len(rows)} items). Fill key_correct / supported with y, n or ?")


def score(args):
    rows = list(csv.DictReader(open(args.file, encoding="utf-8-sig")))
    for kind in ("question", "explanation"):
        rs = [r for r in rows if r["kind"] == kind]
        if not rs:
            continue
        print(f"\n{kind}s: {len(rs)}")
        for col in (["key_correct", "supported"] if kind == "question" else ["supported"]):
            vals = [r[col].strip().lower()[:1] for r in rs]
            done = [v for v in vals if v in ("y", "n")]
            if not done:
                print(f"  {col}: not reviewed yet")
                continue
            print(f"  {col}: {done.count('y')}/{len(done)} = {done.count('y') / len(done):.0%} "
                  f"(unsure: {vals.count('?')}, blank: {vals.count('')})")
        flagged = [r for r in rs if r["auto_flag"]]
        if flagged and kind == "question":
            bad = [r for r in flagged if r["supported"].strip().lower().startswith("n") or r["key_correct"].strip().lower().startswith("n")]
            print(f"  auto-flagged: {len(flagged)}, of which reviewers rejected {len(bad)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("make")
    m.add_argument("--fixture", default=str(ROOT / "eval" / "fixtures" / "cv_course.json"))
    m.add_argument("--explanations", type=int, default=11)
    s = sub.add_parser("score")
    s.add_argument("file")
    a = ap.parse_args()
    make(a) if a.cmd == "make" else score(a)
