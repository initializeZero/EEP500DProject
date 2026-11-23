"""The optional access code gates the whole app and is never rendered back."""
import os

from streamlit.testing.v1 import AppTest

APP = os.path.join(os.path.dirname(__file__), "..", "app.py")
CODE = "let-me-in-123"


def test_no_gate_without_code(monkeypatch):
    monkeypatch.delenv("COURSEPILOT_ACCESS_CODE", raising=False)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert not [w for w in at.text_input if w.label == "Access code"]


def test_gate_blocks_until_correct_code(monkeypatch):
    monkeypatch.setenv("COURSEPILOT_ACCESS_CODE", CODE)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert [w.label for w in at.text_input] == ["Access code"]       # nothing else rendered
    assert not at.button or all("Upload" not in (b.label or "") for b in at.button)

    at.text_input[0].input("wrong")          # form fields: set and submit in the same run
    at.button[0].click().run()
    assert at.error and [w.label for w in at.text_input] == ["Access code"]

    at.text_input[0].input(CODE)
    at.button[0].click().run()
    assert not at.exception
    assert not [w for w in at.text_input if w.label == "Access code"]
    assert CODE not in str([w.value for w in at.text_input])
