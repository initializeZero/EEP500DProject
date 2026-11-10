"""FR-4: deterministic grading against the stored answer key. No model calls here, ever."""
from __future__ import annotations

from .models import OPTION_LETTERS, Attempt, Question


def grade(question: Question, selected_option: str) -> Attempt:
    sel = (selected_option or "").strip().upper()[:1]
    if sel not in OPTION_LETTERS:
        raise ValueError(f"selected option must be one of {OPTION_LETTERS}, got {selected_option!r}")
    return Attempt(question_id=question.question_id, topic=question.topic, selected_option=sel,
                   correct_option=question.correct_option, is_correct=(sel == question.correct_option),
                   purpose=question.purpose)
