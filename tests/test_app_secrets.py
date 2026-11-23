"""API keys and the page.

- The server's key is never sent to the browser, not even inside a masked widget.
- A visitor may enter their own key: the field starts empty, is cleared after use, and the key is never rendered back.
"""
import os

import pytest
from streamlit.testing.v1 import AppTest

SECRET = "sk-test-SERVER-DO-NOT-LEAK-1234567890"
USER = "sk-test-VISITOR-OWN-KEY-0987654321abcd"
APP = os.path.join(os.path.dirname(__file__), "..", "app.py")


def _rendered(at) -> str:
    parts = []
    for kind in ("text_input", "caption", "markdown", "error", "info", "warning", "success", "button"):
        for el in getattr(at, kind):
            for attr in ("value", "label", "body", "placeholder", "help"):
                parts.append(str(getattr(el, attr, "")))
    return "\n".join(parts)


def _key_field(at):
    return [w for w in at.text_input if w.label == "Your OpenAI API key"]


@pytest.fixture
def accept_keys(monkeypatch):
    import coursepilot.llm as llm
    monkeypatch.setattr(llm, "check_api_key", lambda key, timeout=10.0: None)


def test_server_key_never_rendered(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    monkeypatch.delenv("COURSEPILOT_REQUIRE_USER_KEY", raising=False)
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    assert SECRET not in _rendered(at)
    field = _key_field(at)
    assert len(field) == 1 and field[0].value == ""            # visitor field exists and starts empty


def test_visitor_key_is_used_and_never_shown(monkeypatch, accept_keys):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    at = AppTest.from_file(APP, default_timeout=30).run()
    _key_field(at)[0].input(USER)
    [b for b in at.button if b.label == "Use my key"][0].click().run()
    assert not at.exception
    assert at.session_state["_user_openai_key"] == USER
    assert not _key_field(at)                                    # replaced by "your own key" + Forget button
    text = _rendered(at)
    assert USER not in text and SECRET not in text
    assert "your own key" in text
    [b for b in at.button if b.label == "Forget my key"][0].click().run()
    assert "_user_openai_key" not in at.session_state
    assert _key_field(at)[0].value == ""


def test_require_user_key_mode(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    monkeypatch.setenv("COURSEPILOT_REQUIRE_USER_KEY", "1")
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    text = _rendered(at)
    assert "needs your own OpenAI API key" in text and "API key needed" not in SECRET
    assert SECRET not in text


def test_invalid_visitor_key_rejected(monkeypatch):
    import coursepilot.llm as llm
    monkeypatch.setattr(llm, "check_api_key", lambda key, timeout=10.0: "OpenAI rejected this key.")
    at = AppTest.from_file(APP, default_timeout=30).run()
    _key_field(at)[0].input("sk-wrong-key-000000000000000000")
    [b for b in at.button if b.label == "Use my key"][0].click().run()
    assert "_user_openai_key" not in at.session_state
    assert [e.value for e in at.error] == ["OpenAI rejected this key."]
    assert "sk-wrong" not in _rendered(at)


def test_llm_fresh_keeps_key_and_redacts_errors():
    from coursepilot.llm import OpenAILLM, redact
    llm = OpenAILLM(model="m", api_key=USER)
    clone = llm.fresh()
    assert clone._api_key == USER and clone.model == "m" and clone is not llm
    assert USER not in repr(llm)
    assert USER not in redact(f"Incorrect API key provided: {USER}", USER)
    assert "sk-proj-abc" not in redact("Incorrect API key provided: sk-proj-abc123****wxyz.")
