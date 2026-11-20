"""Thin LLM wrapper: one JSON-returning call + a meter for call counts and latency.

Providers (all configuration is server-side, from the environment or .env):
- "openai": `OpenAILLM`, Responses API. Key OPENAI_API_KEY, model COURSEPILOT_MODEL.
- "custom": `CompatibleLLM`, any OpenAI-compatible Chat Completions endpoint.
  Key CUSTOM_API_KEY (the provider is enabled only when it is set), base URL
  CUSTOM_API_BASE_URL (default http://127.0.0.1:3425/v1), default model CUSTOM_API_MODEL.
`make_llm()` builds either; COURSEPILOT_PROVIDER picks the default. `ScriptedLLM`
replays canned responses for tests and offline eval.
"""
from __future__ import annotations

import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Callable


def _load_dotenv():
    """Fill missing env vars from <project>/.env (KEY=VALUE lines). The file is gitignored."""
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
    if not os.path.exists(path):
        return
    for line in open(path):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip().removeprefix("export ").strip(), v.strip().strip("'\""))


_load_dotenv()


PROVIDERS = {"openai": "OpenAI", "custom": "Custom (OpenAI-compatible)"}
_KEY_VARS = {"openai": "OPENAI_API_KEY", "custom": "CUSTOM_API_KEY"}
CUSTOM_DEFAULT_BASE_URL = "http://127.0.0.1:3425/v1"


def key_var(provider: str = "openai") -> str:
    return _KEY_VARS[provider]


def server_key_configured(provider: str = "openai") -> bool:
    """True if the server has a key for this provider. Only a boolean, so the key never reaches the UI."""
    return bool(os.environ.get(_KEY_VARS[provider], "").strip())


def default_provider() -> str:
    p = os.environ.get("COURSEPILOT_PROVIDER", "openai").strip().lower()
    return p if p in PROVIDERS else "openai"


def custom_base_url() -> str:
    return os.environ.get("CUSTOM_API_BASE_URL", "").strip() or CUSTOM_DEFAULT_BASE_URL


DEFAULT_MODEL = os.environ.get("COURSEPILOT_MODEL", "gpt-5.6-luna")


def default_model(provider: str = "openai") -> str:
    if provider == "custom":
        return os.environ.get("CUSTOM_API_MODEL", "").strip()
    return DEFAULT_MODEL


@dataclass
class Meter:
    calls: int = 0
    seconds: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    by_purpose: dict[str, int] = field(default_factory=dict)

    def record(self, purpose: str, seconds: float, tokens_in: int = 0, tokens_out: int = 0):
        self.calls += 1
        self.seconds += seconds
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out
        self.by_purpose[purpose] = self.by_purpose.get(purpose, 0) + 1


class LLMError(Exception):
    pass


def parse_json(text: str) -> dict:
    """Parse a JSON object, tolerating ```json fences or leading prose."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if fence:
        text = fence.group(1)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            try:
                return json.loads(text[start:end + 1])
            except json.JSONDecodeError:
                pass
    raise LLMError(f"model did not return valid JSON: {text[:200]!r}")


class BaseLLM:
    def __init__(self):
        self.meter = Meter()
        self.trace: list[dict] | None = None   # set to [] to record every call (prompt, raw output, tokens)

    def _raw(self, system: str, user: str) -> tuple[str, int, int]:
        raise NotImplementedError

    JSON_RETRY_NOTE = ("\n\nYour previous reply was not a valid JSON object. Reply again with ONLY the JSON object "
                       "described above: no markdown, no code fences, no extra text.")

    def json_call(self, system: str, user: str, purpose: str = "other", retries: int = 1) -> dict:
        """One model call that must yield a JSON object. A non-JSON reply is retried `retries` times with a
        reminder; every attempt is a real call and is counted in the meter."""
        for attempt in range(retries + 1):
            prompt = user if attempt == 0 else user + self.JSON_RETRY_NOTE
            t0 = time.time()
            text, tin, tout = self._raw(system, prompt)
            self.meter.record(purpose if attempt == 0 else f"{purpose}:json_retry", time.time() - t0, tin, tout)
            if self.trace is not None:   # eval harness: keep every call for failure tracing
                self.trace.append({"purpose": purpose, "user": prompt, "raw": text, "tokens_in": tin,
                                   "tokens_out": tout, "seconds": round(time.time() - t0, 3), "attempt": attempt})
            try:
                return parse_json(text)
            except LLMError:
                if attempt == retries:
                    raise


class OpenAILLM(BaseLLM):
    def __init__(self, model: str = DEFAULT_MODEL, api_key: str | None = None, reasoning_effort: str | None = "low"):
        super().__init__()
        from openai import OpenAI
        api_key = api_key or os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise LLMError("OPENAI_API_KEY is not set (export it, or put it in CoursePilotProject/.env)")
        self.client = OpenAI(api_key=api_key)
        self.model = model
        self.reasoning_effort = reasoning_effort

    def _raw(self, system: str, user: str) -> tuple[str, int, int]:
        kwargs = {
            "model": self.model,
            "input": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "text": {"format": {"type": "json_object"}},
        }
        if self.reasoning_effort:
            kwargs["reasoning"] = {"effort": self.reasoning_effort}
        try:
            resp = self.client.responses.create(**kwargs)
        except Exception as e:
            raise LLMError(f"OpenAI call failed: {e}") from e
        u = getattr(resp, "usage", None)
        return resp.output_text, getattr(u, "input_tokens", 0) or 0, getattr(u, "output_tokens", 0) or 0


class CompatibleLLM(BaseLLM):
    """Any OpenAI-compatible server via Chat Completions (the most widely supported endpoint)."""

    provider = "custom"

    def __init__(self, model: str | None = None, api_key: str | None = None, base_url: str | None = None,
                 reasoning_effort: str | None = None):
        super().__init__()
        from openai import OpenAI
        api_key = api_key or os.environ.get("CUSTOM_API_KEY", "").strip()
        if not api_key:
            raise LLMError("CUSTOM_API_KEY is not set (put it in CoursePilotProject/.env)")
        self.model = (model or default_model("custom")).strip()
        if not self.model:
            raise LLMError("no model given for the custom provider (set CUSTOM_API_MODEL or pick one)")
        self.client = OpenAI(api_key=api_key, base_url=base_url or custom_base_url())
        self.reasoning_effort = reasoning_effort
        self._json_mode = True

    def _raw(self, system: str, user: str) -> tuple[str, int, int]:
        kwargs = {"model": self.model,
                  "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        if self.reasoning_effort:
            kwargs["reasoning_effort"] = self.reasoning_effort
        try:
            if self._json_mode:
                try:
                    resp = self.client.chat.completions.create(response_format={"type": "json_object"}, **kwargs)
                except Exception as e:  # some compatible servers reject response_format → plain call, parse leniently
                    if "response_format" not in str(e) and "json" not in str(e).lower():
                        raise
                    self._json_mode = False
                    resp = self.client.chat.completions.create(**kwargs)
            else:
                resp = self.client.chat.completions.create(**kwargs)
        except Exception as e:
            raise LLMError(f"custom API call failed: {type(e).__name__}: {str(e)[:300]}") from e
        if not resp.choices:
            raise LLMError("custom API returned no choices")
        u = getattr(resp, "usage", None)
        return (resp.choices[0].message.content or "", getattr(u, "prompt_tokens", 0) or 0,
                getattr(u, "completion_tokens", 0) or 0)


def list_models(provider: str, timeout: float = 5.0) -> list[str]:
    """Model ids the provider offers (server-side call). Empty list when unknown or unreachable."""
    if provider != "custom" or not server_key_configured("custom"):
        return []
    try:
        from openai import OpenAI
        client = OpenAI(api_key=os.environ["CUSTOM_API_KEY"].strip(), base_url=custom_base_url(), timeout=timeout)
        return sorted(m.id for m in client.models.list())
    except Exception:
        return []


def make_llm(provider: str | None = None, model: str | None = None) -> BaseLLM:
    """Build the LLM client for a provider; key and endpoint come from the server environment only."""
    provider = provider or default_provider()
    if provider not in PROVIDERS:
        raise LLMError(f"unknown provider {provider!r}; use one of {list(PROVIDERS)}")
    model = (model or default_model(provider)).strip()
    if provider == "custom":
        return CompatibleLLM(model=model)
    return OpenAILLM(model=model)


class ScriptedLLM(BaseLLM):
    """Returns responses from a function `(purpose, system, user) -> dict | str`, or a list in order."""

    def __init__(self, script: Callable[[str, str, str], dict | str] | list):
        super().__init__()
        self.script = script
        self._purpose = "other"
        self.log: list[tuple[str, str]] = []

    def json_call(self, system: str, user: str, purpose: str = "other", retries: int = 1) -> dict:
        self._purpose = purpose
        return super().json_call(system, user, purpose, retries)

    def _raw(self, system: str, user: str) -> tuple[str, int, int]:
        self.log.append((self._purpose, user))
        if callable(self.script):
            out = self.script(self._purpose, system, user)
        else:
            if not self.script:
                raise LLMError("ScriptedLLM ran out of responses")
            out = self.script.pop(0)
        return (out if isinstance(out, str) else json.dumps(out)), 0, 0
