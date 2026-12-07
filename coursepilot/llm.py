"""Thin LLM wrapper: one JSON-returning call + a meter for call counts and latency.

`OpenAILLM` uses the Responses API (key from OPENAI_API_KEY, model from
COURSEPILOT_MODEL). `ScriptedLLM` replays canned responses for tests and offline eval.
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


def server_key_configured() -> bool:
    """True if the server has an API key. Returns only a boolean so the key itself never reaches the UI."""
    return bool(os.environ.get("OPENAI_API_KEY", "").strip())


def require_user_key() -> bool:
    """COURSEPILOT_REQUIRE_USER_KEY=1: visitors must bring their own key; the server key is never used for them."""
    return os.environ.get("COURSEPILOT_REQUIRE_USER_KEY", "").strip() == "1"


_KEY_LIKE = re.compile(r"sk-[A-Za-z0-9_\-*]{6,}")


def redact(text: str, key: str | None = None) -> str:
    """Remove an API key (and anything key-shaped) from a message before it is shown or logged."""
    text = str(text)
    if key:
        text = text.replace(key, "[key]")
    return _KEY_LIKE.sub("sk-[redacted]", text)


def check_api_key(key: str, timeout: float = 10.0) -> str | None:
    """Cheap validity check for a user-supplied key (lists models; no tokens spent). None if it works, else why not."""
    key = (key or "").strip()
    if not key or len(key) < 20 or any(c.isspace() for c in key):
        return "That does not look like an OpenAI API key."
    try:
        from openai import AuthenticationError, OpenAI
        OpenAI(api_key=key, timeout=timeout, max_retries=0).models.list()
        return None
    except AuthenticationError:
        return "OpenAI rejected this key."
    except Exception as e:  # network problems, permissions, ...
        return f"Could not verify the key: {redact(type(e).__name__ + ': ' + str(e), key)[:160]}"


DEFAULT_MODEL = os.environ.get("COURSEPILOT_MODEL", "gpt-5.6-luna")


@dataclass
class Meter:
    calls: int = 0
    seconds: float = 0.0
    tokens_in: int = 0
    tokens_out: int = 0
    by_purpose: dict[str, int] = field(default_factory=dict)
    tokens_by_purpose: dict[str, int] = field(default_factory=dict)   # input + output tokens per call purpose
    tokens_cached: int = 0                                           # input tokens served from the provider's prompt cache

    def record(self, purpose: str, seconds: float, tokens_in: int = 0, tokens_out: int = 0, cached: int = 0):
        self.calls += 1
        self.seconds += seconds
        self.tokens_in += tokens_in
        self.tokens_out += tokens_out
        self.tokens_cached += cached
        self.by_purpose[purpose] = self.by_purpose.get(purpose, 0) + 1
        self.tokens_by_purpose[purpose] = self.tokens_by_purpose.get(purpose, 0) + tokens_in + tokens_out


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

    last_cached: int = 0   # cached input tokens of the most recent call (providers that report it)

    def json_call(self, system: str, user: str, purpose: str = "other") -> dict:
        t0 = time.time()
        self.last_cached = 0
        text, tin, tout = self._raw(system, user)
        self.meter.record(purpose, time.time() - t0, tin, tout, self.last_cached)
        if self.trace is not None:   # eval harness: keep every call for failure tracing
            self.trace.append({"purpose": purpose, "user": user, "raw": text, "tokens_in": tin, "tokens_out": tout,
                               "seconds": round(time.time() - t0, 3)})
        return parse_json(text)


class OpenAILLM(BaseLLM):
    def __init__(self, model: str = DEFAULT_MODEL, api_key: str | None = None, reasoning_effort: str | None = "low"):
        super().__init__()
        from openai import OpenAI
        api_key = api_key or os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise LLMError("OPENAI_API_KEY is not set (export it, or put it in .env in the project root)")
        self.client = OpenAI(api_key=api_key)
        self._api_key = api_key          # kept only to build fresh clients with the same key (never displayed)
        self.model = model
        self.reasoning_effort = reasoning_effort

    def fresh(self) -> "OpenAILLM":
        """A new client (own meter) with the same model and key, e.g. for the Agent Lab replay."""
        return OpenAILLM(model=self.model, api_key=self._api_key, reasoning_effort=self.reasoning_effort)

    def __repr__(self):
        return f"OpenAILLM(model={self.model!r})"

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
            raise LLMError(f"OpenAI call failed: {redact(e, self._api_key)}") from e
        u = getattr(resp, "usage", None)
        details = getattr(u, "input_tokens_details", None)
        self.last_cached = getattr(details, "cached_tokens", 0) or 0
        return resp.output_text, getattr(u, "input_tokens", 0) or 0, getattr(u, "output_tokens", 0) or 0


class ScriptedLLM(BaseLLM):
    """Returns responses from a function `(purpose, system, user) -> dict | str`, or a list in order."""

    def __init__(self, script: Callable[[str, str, str], dict | str] | list):
        super().__init__()
        self.script = script
        self._purpose = "other"
        self.log: list[tuple[str, str]] = []

    def json_call(self, system: str, user: str, purpose: str = "other") -> dict:
        self._purpose = purpose
        return super().json_call(system, user, purpose)

    def _raw(self, system: str, user: str) -> tuple[str, int, int]:
        self.log.append((self._purpose, user))
        if callable(self.script):
            out = self.script(self._purpose, system, user)
        else:
            if not self.script:
                raise LLMError("ScriptedLLM ran out of responses")
            out = self.script.pop(0)
        return (out if isinstance(out, str) else json.dumps(out)), 0, 0
