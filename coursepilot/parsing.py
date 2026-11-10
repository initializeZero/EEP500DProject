"""FR-1 / FR-2: PDF and PPTX → MaterialChunks with file + page/slide references."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .models import MaterialChunk

MAX_FILES = 5
MIN_CHARS = 30          # pages/slides with less usable text than this are skipped
MAX_CHUNK_WORDS = 220   # long pages are split; each piece keeps the same page number


class ParseError(Exception):
    pass


@dataclass
class ParseReport:
    chunks: list[MaterialChunk] = field(default_factory=list)
    errors: dict[str, str] = field(default_factory=dict)       # file → message
    skipped: dict[str, list[int]] = field(default_factory=dict)  # file → empty pages/slides


def _clean(text: str) -> str:
    text = text.replace("\x00", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _split(text: str, max_words: int = MAX_CHUNK_WORDS) -> list[str]:
    words = text.split()
    if len(words) <= max_words:
        return [text]
    return [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)]


def _pdf_units(path: Path) -> list[str]:
    import pymupdf
    try:
        with pymupdf.open(path) as doc:
            return [page.get_text("text") for page in doc]
    except Exception as e:  # corrupted / encrypted
        raise ParseError(f"could not open PDF: {e}") from e


def _pptx_units(path: Path) -> list[str]:
    from pptx import Presentation
    try:
        prs = Presentation(str(path))
    except Exception as e:
        raise ParseError(f"could not open PPTX: {e}") from e
    units = []
    for slide in prs.slides:
        parts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                parts.append(shape.text_frame.text)
            elif getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    parts.append(" | ".join(c.text for c in row.cells))
        if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
            notes = slide.notes_slide.notes_text_frame.text
            if notes.strip():
                parts.append(f"[Notes] {notes}")
        units.append("\n".join(parts))
    return units


def parse_file(path: str | Path, display_name: str | None = None,
               id_prefix: str | None = None) -> tuple[list[MaterialChunk], list[int]]:
    """Return (chunks, empty_unit_numbers). Raises ParseError if nothing usable.

    Chunk ids look like `L2_p14` (file prefix + page/slide); short ids keep prompts compact."""
    path = Path(path)
    name = display_name or path.name
    ext = path.suffix.lower()
    if ext == ".pdf":
        units, kind = _pdf_units(path), "page"
    elif ext == ".pptx":
        units, kind = _pptx_units(path), "slide"
    else:
        raise ParseError(f"unsupported file type '{ext}' (only .pdf and .pptx)")

    stem = id_prefix or (re.sub(r"[^A-Za-z0-9]+", "_", Path(name).stem).strip("_")[:16] or "file")
    chunks, empty = [], []
    for n, raw in enumerate(units, start=1):
        text = _clean(raw)
        if len(text) < MIN_CHARS:
            empty.append(n)
            continue
        for j, piece in enumerate(_split(text)):
            cid = f"{stem}_{kind[0]}{n}" + (f"_{j}" if j else "")
            chunks.append(MaterialChunk(chunk_id=cid, file_name=name, page_or_slide=n, text=piece, kind=kind))
    if not chunks:
        raise ParseError("no usable text found (scanned images are not supported in v1)")
    return chunks, empty


def parse_files(paths: list[str | Path], names: list[str] | None = None) -> ParseReport:
    report = ParseReport()
    if len(paths) > MAX_FILES:
        raise ParseError(f"at most {MAX_FILES} files per session (got {len(paths)})")
    names = names or [Path(p).name for p in paths]
    for i, (p, name) in enumerate(zip(paths, names), start=1):
        try:
            chunks, empty = parse_file(p, name, id_prefix=f"L{i}")
            report.chunks.extend(chunks)
            if empty:
                report.skipped[name] = empty
        except ParseError as e:
            report.errors[name] = str(e)
    return report
