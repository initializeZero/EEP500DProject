"""FR-3: topic extraction, grounded MCQ generation (with validation / flagging), and explanations."""
from __future__ import annotations

import random
import re
import uuid

from . import prompts
from .llm import BaseLLM, LLMError
from .models import OPTION_LETTERS, MaterialChunk, Question
from .retrieval import RetrievalIndex

_STOP = set("the a an of to in and or for is are be by on with as at that this it its from which what".split())


def extract_topics(chunks: list[MaterialChunk], llm: BaseLLM, chars_per_chunk: int = 300,
                   budget_chars: int = 120_000) -> dict[str, list[str]]:
    """Ask the model to group chunks into topics. Returns {topic: [chunk_id, ...]} with only valid ids.

    Every chunk is shown (truncated) so topics cover all files; if that exceeds the budget,
    chunks are sampled evenly across the whole course rather than taking the first N.
    """
    per = chars_per_chunk + 80
    sample = chunks
    if len(chunks) * per > budget_chars:
        step = len(chunks) / (budget_chars // per)
        sample = [chunks[int(i * step)] for i in range(budget_chars // per)]
    data = llm.json_call(prompts.TOPICS_SYSTEM, prompts.format_chunks(sample, max_chars=chars_per_chunk),
                         purpose="topics")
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
    trap = str(raw.get("trap_option", "") or "").strip().upper()[:1]
    if trap in OPTION_LETTERS and trap != correct:      # the distractor a student with the suspected confusion picks
        clean["trap_option"] = trap
    if not ids:
        return clean, "no valid source chunk cited"
    src = " ".join(chunks_by_id[i].text for i in ids)
    answer = clean["options"][OPTION_LETTERS.index(correct)]
    words = _content_words(answer)
    if words and not (words & _content_words(src)):
        return clean, "correct answer has no word overlap with cited sources"
    return clean, ""


def select_chunks(topic: str, chunk_ids: list[str], index: RetrievalIndex, anchor: Question | None = None,
                  max_chunks: int = 6, offset: int = 0) -> list[MaterialChunk]:
    """Material for one question.

    - follow-up (anchor given): the missed question's sources plus the closest chunks to it,
      so the new question stays on the concept the student got wrong;
    - initial: an evenly spaced slice of the topic's chunks (shifted by `offset` for variety).
    """
    topic_chunks = index.get(chunk_ids)
    if anchor is not None:
        chosen = index.get(anchor.source_chunk_ids)
        seen = {c.chunk_id for c in chosen}
        in_topic = set(chunk_ids)
        hits = index.search(f"{anchor.prompt} {anchor.options[OPTION_LETTERS.index(anchor.correct_option)]}", k=12)
        hits.sort(key=lambda h: (h[0].chunk_id not in in_topic, -h[1]))   # prefer same-topic neighbours
        for c, _ in hits:
            if len(chosen) >= max_chunks:
                break
            if c.chunk_id not in seen:
                chosen.append(c)
                seen.add(c.chunk_id)
        return chosen
    if not topic_chunks:
        return [c for c, _ in index.search(topic, k=3)]
    if len(topic_chunks) <= max_chunks:
        return topic_chunks
    step = len(topic_chunks) / max_chunks
    return [topic_chunks[(int(i * step) + offset) % len(topic_chunks)] for i in range(max_chunks)]


_POSITIONAL = re.compile(r"\b(all|none|both) of the above\b|\b(?:options? )?[A-D] (?:and|or) [A-D]\b", re.I)


def shuffle_options(clean: dict, seed: str) -> dict:
    """Models tend to put the right answer first; shuffle so the key is evenly spread over A-D.

    Seeded by the question id, so the order is reproducible. Options that refer to other options
    by position ("all of the above", "A and B") are left in place.
    """
    if any(_POSITIONAL.search(o) for o in clean["options"]):
        return clean
    right = clean["options"][OPTION_LETTERS.index(clean["correct_option"])]
    trap = clean["options"][OPTION_LETTERS.index(clean["trap_option"])] if clean.get("trap_option") else None
    opts = list(clean["options"])
    random.Random(seed).shuffle(opts)
    out = {**clean, "options": opts, "correct_option": OPTION_LETTERS[opts.index(right)]}
    if trap is not None:
        out["trap_option"] = OPTION_LETTERS[opts.index(trap)]
    return out


def generate_questions(topic: str, chunk_ids: list[str], index: RetrievalIndex, llm: BaseLLM,
                       purpose: str = "initial", n: int = 1, avoid: list[str] | None = None,
                       keep_flagged: bool = True, anchor: Question | None = None, guidance: str = "",
                       extra_chunk_ids: list[str] | None = None, probes: str = "") -> list[Question]:
    chunks = select_chunks(topic, chunk_ids, index, anchor=anchor, offset=len(avoid or []))
    have = {c.chunk_id for c in chunks}
    chunks += [c for c in index.get(extra_chunk_ids or []) if c.chunk_id not in have]   # e.g. the confused concept's slide
    if not chunks:
        return []
    data = llm.json_call(prompts.QUESTION_SYSTEM,
                         prompts.question_user(topic, chunks, purpose, n, avoid or [], anchor=anchor, guidance=guidance),
                         purpose=f"question:{purpose}")
    allowed = {c.chunk_id for c in chunks}
    out = []
    for raw in data.get("questions", [])[:n]:
        clean, flag = validate_question(raw, allowed, index.by_id)
        if clean is None or (flag and not keep_flagged):
            continue
        qid = f"q_{uuid.uuid4().hex[:8]}"
        shuffled = shuffle_options(clean, qid)
        if not probes:
            shuffled.pop("trap_option", None)
        out.append(Question(question_id=qid, topic=topic, purpose=purpose, probes=probes if shuffled.get("trap_option") else "",
                            flagged=bool(flag), flag_reason=flag, **shuffled))
    return out


def explain(topic: str, question: Question, index: RetrievalIndex, llm: BaseLLM, k: int = 3,
            contrast: str = "", chosen_text: str = "", extra_chunk_ids: list[str] | None = None) -> dict:
    """Grounded explanation. Never invents: returns supported=False when retrieval finds nothing."""
    chunks = index.get(question.source_chunk_ids)
    seen = {c.chunk_id for c in chunks}
    for c, _ in index.search(f"{topic} {question.prompt}", k=k):
        if c.chunk_id not in seen:
            chunks.append(c)
            seen.add(c.chunk_id)
    for c in index.get(extra_chunk_ids or []):
        if c.chunk_id not in seen:
            chunks.append(c)
            seen.add(c.chunk_id)
    if not chunks:
        return {"explanation": "The uploaded materials do not contain enough to explain this.", "source_chunk_ids": [],
                "supported": False}
    focus = prompts.contrast_explain(chosen_text, contrast) if contrast else ""
    user = (f"Topic: {topic}\nQuestion: {prompts.item(question.prompt)}\nCorrect answer: "
            f"{prompts.item(question.options[OPTION_LETTERS.index(question.correct_option)])}\n{focus}\n"
            f"{prompts.format_chunks(chunks)}")
    data = llm.json_call(prompts.EXPLAIN_SYSTEM, user, purpose="explain")
    ids = [i for i in data.get("source_chunk_ids", []) if i in seen]
    return {"explanation": str(data.get("explanation", "")), "source_chunk_ids": ids,
            "supported": bool(data.get("supported", True)) and bool(ids)}
