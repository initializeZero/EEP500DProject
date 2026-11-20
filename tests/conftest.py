import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from coursepilot.llm import ScriptedLLM  # noqa: E402
from coursepilot.models import MaterialChunk  # noqa: E402
from coursepilot.retrieval import RetrievalIndex  # noqa: E402

FIXTURE = Path(__file__).resolve().parent.parent / "eval" / "fixtures" / "fixture_course.json"


@pytest.fixture
def course():
    d = json.loads(FIXTURE.read_text())
    return [MaterialChunk.from_dict(c) for c in d["chunks"]], d["topics"], d


@pytest.fixture
def index(course):
    return RetrievalIndex(course[0], use_embeddings=False)


@pytest.fixture
def sample_pdf(tmp_path):
    import pymupdf
    doc = pymupdf.open()
    for text in ["Gradient descent moves parameters against the gradient of the loss function.",
                 "",  # empty page → skipped
                 "Overfitting means low training error but high validation error on held-out data."]:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text, fontsize=11)
    p = tmp_path / "lecture1.pdf"
    doc.save(p)
    return p


@pytest.fixture
def sample_pptx(tmp_path):
    from pptx import Presentation
    from pptx.util import Inches
    prs = Presentation()
    for title, body in [("Precision", "Precision is TP divided by TP plus FP, over predicted positives."),
                        ("Recall", "Recall is TP divided by TP plus FN, over actual positives.")]:
        s = prs.slides.add_slide(prs.slide_layouts[5])
        s.shapes.title.text = title
        s.shapes.add_textbox(Inches(1), Inches(2), Inches(6), Inches(1)).text_frame.text = body
    p = tmp_path / "lecture2.pptx"
    prs.save(p)
    return p


def fake_course_llm(purpose, system, user):
    """Scripted LLM good enough to drive the full workflow offline."""
    if purpose == "topics":
        return {"topics": [{"topic": "Gradient descent", "chunk_ids": ["L1_p3", "L1_p4"]},
                           {"topic": "Precision and recall", "chunk_ids": ["L3_p2"]}]}
    if purpose.startswith("question"):
        if "Precision" in user.split("\n")[0]:
            return {"questions": [{"prompt": "Recall equals?", "options": ["TP/(TP+FP)", "TP/(TP+FN)", "TN/N", "1"],
                                   "correct_option": "B", "explanation": "lec3 p.2", "source_chunk_ids": ["L3_p2"]}]}
        n = user.count("\n- ")  # number of prompts to avoid → unique question text
        return {"questions": [{"prompt": f"What does a too-large learning rate cause? (v{n})",
                               "options": ["slow convergence", "overshoot and diverge", "zero gradient", "nothing"],
                               "correct_option": "B", "explanation": "lec1 p.4", "source_chunk_ids": ["L1_p4"]}]}
    if purpose == "explain":
        return {"explanation": "Large steps overshoot the minimum.", "source_chunk_ids": ["L1_p4"], "supported": True}
    if purpose == "agent_decision":
        return {"action": "explain", "topic": "Gradient descent", "source_chunk_ids": ["L1_p4"], "reason": "first miss"}
    raise AssertionError(purpose)


@pytest.fixture
def fake_llm():
    return ScriptedLLM(fake_course_llm)
