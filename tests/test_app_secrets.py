"""API keys and the custom endpoint must never be sent to the browser, not even inside a masked widget."""
import os
import sys
import types

import pytest
from streamlit.testing.v1 import AppTest

SECRET = "sk-test-DO-NOT-LEAK-1234567890"
CUSTOM_SECRET = "cu-test-DO-NOT-LEAK-0987654321"
CUSTOM_URL = "http://10.9.8.7:9999/v1"
APP = os.path.join(os.path.dirname(__file__), "..", "app.py")


def _rendered_text(at) -> str:
    parts = []
    for kind in ("text_input", "selectbox", "radio", "caption", "markdown", "error", "info", "warning"):
        for el in getattr(at, kind):
            for attr in ("value", "label", "options", "body"):
                parts.append(str(getattr(el, attr, "")))
    return "\n".join(parts)


@pytest.mark.parametrize("provider", ["openai", "custom"])
def test_keys_and_endpoint_never_rendered(monkeypatch, provider):
    import coursepilot.llm as llm
    monkeypatch.setenv("OPENAI_API_KEY", SECRET)
    monkeypatch.setenv("CUSTOM_API_KEY", CUSTOM_SECRET)
    monkeypatch.setenv("CUSTOM_API_BASE_URL", CUSTOM_URL)
    monkeypatch.setenv("COURSEPILOT_PROVIDER", provider)
    monkeypatch.setattr(llm, "list_models", lambda p, timeout=5.0: ["m-small", "m-large"] if p == "custom" else [])
    at = AppTest.from_file(APP, default_timeout=30).run()
    assert not at.exception
    text = _rendered_text(at)
    for secret in (SECRET, CUSTOM_SECRET, CUSTOM_URL, "10.9.8.7"):
        assert secret not in text
    assert not [w for w in at.text_input if "key" in (w.label or "").lower()]
    if provider == "custom":
        assert [w for w in at.selectbox if w.label == "Model"][0].options == ["m-small", "m-large"]


def test_custom_provider_requires_key(monkeypatch):
    from coursepilot.llm import LLMError, make_llm, server_key_configured
    monkeypatch.delenv("CUSTOM_API_KEY", raising=False)
    assert not server_key_configured("custom")
    with pytest.raises(LLMError, match="CUSTOM_API_KEY"):
        make_llm("custom", "any-model")


def test_custom_llm_falls_back_when_json_mode_rejected(monkeypatch):
    """Some compatible servers reject response_format; the client retries without it and parses leniently."""
    from coursepilot.llm import CompatibleLLM
    calls = []

    def create(**kw):
        calls.append(kw)
        if "response_format" in kw:
            raise RuntimeError("Unsupported parameter: response_format")
        msg = types.SimpleNamespace(content='Sure:\n```json\n{"ok": true}\n```')
        return types.SimpleNamespace(choices=[types.SimpleNamespace(message=msg)],
                                     usage=types.SimpleNamespace(prompt_tokens=5, completion_tokens=3))

    fake = types.SimpleNamespace(chat=types.SimpleNamespace(completions=types.SimpleNamespace(create=create)))
    monkeypatch.setitem(sys.modules, "openai", types.SimpleNamespace(OpenAI=lambda **kw: fake))
    llm = CompatibleLLM(model="m", api_key="k", base_url="http://x/v1")
    assert llm.json_call("s", "u") == {"ok": True}
    assert llm.json_call("s", "u") == {"ok": True}
    assert ["response_format" in c for c in calls] == [True, False, False]   # json mode tried once, then off
    assert (llm.meter.calls, llm.meter.tokens_in, llm.meter.tokens_out) == (2, 10, 6)
