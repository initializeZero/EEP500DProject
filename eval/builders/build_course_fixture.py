"""Freeze a real course into an evaluation fixture: topics + a reviewed question bank.

    python eval/builders/build_course_fixture.py --out eval/fixtures/cv_course.json test_slide_docs/2026-*.pdf

The fixture stores topics, questions and chunk ids, but NOT the lecture text: chunks are
re-extracted from `source_files` at eval time (parsing is deterministic) and checked
against the stored per-file SHA-256 and chunk counts. Lecture files stay out of git.

Generated questions are a draft. Review every one (key correct? supported by the cited
pages?) and set "reviewed": true / fix or delete before using the fixture for results.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from coursepilot.generation import extract_topics, generate_questions  # noqa: E402
from coursepilot.prompts import BASIC_LEVEL  # noqa: E402
from coursepilot.llm import OpenAILLM  # noqa: E402
from coursepilot.parsing import parse_files  # noqa: E402
from coursepilot.retrieval import RetrievalIndex  # noqa: E402


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(args):
    paths = [Path(p).resolve() for p in sorted(args.files)]
    rep = parse_files(paths)
    if rep.errors:
        sys.exit(f"parse errors: {rep.errors}")
    index = RetrievalIndex(rep.chunks, use_embeddings=False)
    llm = OpenAILLM()
    t = time.time()
    topics = extract_topics(rep.chunks, llm)
    print(f"{len(topics)} topics")
    questions = []
    for topic, ids in topics.items():
        made: list = []
        for _ in range(args.per_topic):  # one call per question → different chunk slices via `avoid` offset
            qs = generate_questions(topic, ids, index, llm, purpose="initial", n=1, avoid=[q.prompt for q in made],
                                    guidance=BASIC_LEVEL if args.basic else "")
            made.extend(qs)
        for i, q in enumerate(made, start=1):
            d = q.to_dict()
            d["question_id"] = f"t{list(topics).index(topic) + 1:02d}q{i}"
            d["reviewed"] = False
            questions.append(d)
        print(f"  {topic}: {len(made)} questions")
    by_file: dict[str, int] = {}
    for c in rep.chunks:
        by_file[c.file_name] = by_file.get(c.file_name, 0) + 1
    fixture = {
        "_note": "Real-course fixture. Lecture text is NOT stored: chunks are re-extracted from source_files. "
                 "Questions are model-generated drafts until 'reviewed' is true.",
        "source_files": [{"path": str(p.relative_to(ROOT)), "sha256": sha256(p), "chunks": by_file[p.name]} for p in paths],
        "topics": topics,
        "questions": questions,
        "build": {"model": llm.model, "level": "basic" if args.basic else "default", "calls": llm.meter.calls, "seconds": round(time.time() - t, 1),
                  "date": time.strftime("%Y-%m-%d")},
    }
    Path(args.out).write_text(json.dumps(fixture, indent=2, ensure_ascii=False))
    print(f"wrote {args.out}: {len(questions)} questions, {llm.meter.calls} calls, {time.time() - t:.0f}s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", default=str(ROOT / "eval" / "fixtures" / "cv_course.json"))
    ap.add_argument("--per-topic", type=int, default=3)
    ap.add_argument("--basic", action="store_true", help="ask for introductory-level questions")
    main(ap.parse_args())
