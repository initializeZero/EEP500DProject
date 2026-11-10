"""FR-3: topic extraction, grounded MCQ generation (with validation / flagging), and explanations."""
from __future__ import annotations

import re
import uuid

from . import prompts
from .llm import BaseLLM, LLMError
from .models import OPTION_LETTERS, MaterialChunk, Question
from .retrieval import RetrievalIndex

_STOP = set("the a an of to in and or for is are be by on with as at that this it its from which what".split())


def extract_topics(chunks: list[MaterialChunk], llm: BaseLLM, max_chunks: int = 40) -> dict[str, list[str]]:
    """Ask the model to group chunks into topics. Returns {topic: [chunk_id, ...]} with only valid ids."""
    sample = chunks[:max_chunks]
    data = llm.json_call(prompts.TOPICS_SYSTEM, prompts.format_chunks(sample, max_chars=600), purpose="topics")
    valid = {c.chunk_id for c in chunks}
    topics: dict[str, list[str]] = {}
    for t in data.get("topics", []):
        name = str(t.get("topic", "")).strip()
        ids = [i for i in t.get("chunk_ids", []) if i in valid]
        if name and ids:
            topics[name] = ids
    if not topics:
        raise LLMError("topic extraction returned no usable topics")
    return topics


def _content_words(s: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", s.lower()) if w not in _STOP and len(w) > 2}


def validate_question(raw: dict, allowed_ids: set[str], chunks_by_id: dict[str, MaterialChunk]) -> tuple[dict | None, str]:
    """Structural checks (reject) and a cheap grounding check (flag). Returns (clean, flag_reason)."""
    opts = raw.get("options")
    if not isinstance(opts, list) or len(opts) != 4 or len({str(o).strip().lower() for o in opts}) != 4:
        return None, "needs exactly 4 distinct options"
    correct = str(raw.get("correct_option", "")).strip().upper()[:1]
    if correct not in OPTION_LETTERS:
        return None, "correct_option must be A-D"
    if not str(raw.get("prompt", "")).strip():
        return None, "empty prompt"
    ids = [i for i in raw.get("source_chunk_ids", []) if i in allowed_ids]
    clean = {"prompt": raw["prompt"].strip(), "options": [str(o).strip() for o in opts], "correct_option": correct,
             "explanation": str(raw.get("explanation", "")).strip(), "source_chunk_ids": ids}
    if not ids:
        return clean, "no valid source chunk cited"
    src = " ".join(chunks_by_id[i].text for i in ids)
    answer = clean["options"][OPTION_LETTERS.index(correct)]
    words = _content_words(answer)
    if words and not (words & _content_words(src)):
        return clean, "correct answer has no word overlap with cited sources"
    return clean, ""


def generate_questions(topic: str, chunk_ids: list[str], index: RetrievalIndex, llm: BaseLLM,
                       purpose: str = "initial", n: int = 1, avoid: list[str] | None = None,
                       keep_flagged: bool = True) -> list[Question]:
    chunks = index.get(chunk_ids)
    if not chunks:  # fall back to retrieval by topic name
        chunks = [c for c, _ in index.search(topic, k=3)]
    if not chunks:
        return []
    data = llm.json_call(prompts.QUESTION_SYSTEM,
                         prompts.question_user(topic, chunks, purpose, n, avoid or []),
                         purpose=f"question:{purpose}")
    allowed = {c.chunk_id for c in chunks}
    out = []
    for raw in data.get("questions", [])[:n]:
        clean, flag = validate_question(raw, allowed, index.by_id)
        if clean is None or (flag and not keep_flagged):
            continue
        out.append(Question(question_id=f"q_{uuid.uuid4().hex[:8]}", topic=topic, purpose=purpose,
                            flagged=bool(flag), flag_reason=flag, **clean))
    return out


def explain(topic: str, question: Question, index: RetrievalIndex, llm: BaseLLM, k: int = 3) -> dict:
    """Grounded explanation. Never invents: returns supported=False when retrieval finds nothing."""
    chunks = index.get(question.source_chunk_ids)
    seen = {c.chunk_id for c in chunks}
    for c, _ in index.search(f"{topic} {question.prompt}", k=k):
        if c.chunk_id not in seen:
            chunks.append(c)
            seen.add(c.chunk_id)
    if not chunks:
        return {"explanation": "The uploaded materials do not contain enough to explain this.", "source_chunk_ids": [],
                "supported": False}
    user = (f"Topic: {topic}\nQuestion: {question.prompt}\nCorrect answer: "
            f"{question.options[OPTION_LETTERS.index(question.correct_option)]}\n\n{prompts.format_chunks(chunks)}")
    data = llm.json_call(prompts.EXPLAIN_SYSTEM, user, purpose="explain")
    ids = [i for i in data.get("source_chunk_ids", []) if i in seen]
    return {"explanation": str(data.get("explanation", "")), "source_chunk_ids": ids,
            "supported": bool(data.get("supported", True)) and bool(ids)}
