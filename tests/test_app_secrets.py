"""The OpenAI key must never be sent to the browser, not even inside a masked widget."""
import os

from streamlit.testing.v1 import AppTest

SECRET = "sk-test-DO-NOT-LEAK-1234567890"


def test_api_key_never_rendered(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    at = AppTest.from_file(os.path.join(os.path.dirname(__file__), "..", "app.py"), default_timeout=30).run()
    assert not at.exception
    assert all(SECRET not in str(w.value) for w in at.text_input)
    assert not [w for w in at.text_input if "key" in (w.label or "").lower()]
