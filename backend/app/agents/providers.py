"""Real LLM provider adapters.

Each adapter turns a ``(system_prompt, user_content)`` pair into a structured JSON
decision plus normalised token usage, or raises :class:`ProviderError`. The router catches
that error and falls back to a mock decision so the workflow always completes.

* OpenAI and Gemini use their official SDKs (declared in ``pyproject.toml``).
* Anthropic and Ollama use stdlib :mod:`urllib` so they add no dependency — they are
  secondary providers for the trading pack (its default roles use OpenAI/Gemini).

All adapters request JSON-only output and parse defensively (markdown fences / stray prose
are tolerated). Roles, providers and models stay three separate concerns: an adapter only
receives the resolved model id and never decides which role it is serving.
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


_DEFAULT_SYSTEM = (
    "You are a precise trading-workflow agent. Follow the supplied instructions exactly "
    "and respond with a single strict JSON object only."
)

_HTTP_TIMEOUT = 60


class ProviderError(RuntimeError):
    """Raised when a real provider call cannot produce a usable JSON decision."""


@dataclass
class ProviderResponse:
    output: dict[str, Any]
    input_tokens: int = 0
    output_tokens: int = 0
    cached_input_tokens: int = 0
    reasoning_tokens: int = 0


# --------------------------------------------------------------------------------------
# Prompt assembly + JSON parsing (shared by every adapter)
# --------------------------------------------------------------------------------------
def build_user_content(payload: Any, schema: dict | None, schema_name: str | None) -> str:
    """Render the runtime payload + (optional) JSON Schema into a single user message."""
    parts = [
        "Evaluate the following workflow input and return your decision.",
        "",
        "INPUT (JSON):",
        json.dumps(_strip_internal(payload), ensure_ascii=False, indent=2, default=str),
        "",
    ]
    if schema:
        parts.append(
            f"Respond with one JSON object only — no prose, no markdown fences — conforming "
            f"to this JSON Schema ({schema_name or 'response'}):"
        )
        parts.append(json.dumps(schema, ensure_ascii=False))
    else:
        parts.append("Respond with one JSON object only (no prose, no markdown fences).")
    return "\n".join(parts)


def _strip_internal(payload: Any) -> Any:
    """Drop engine-internal keys (``_monitor_ctx`` etc.) before showing the model."""
    if isinstance(payload, dict):
        return {k: v for k, v in payload.items() if not str(k).startswith("_")}
    return payload


def parse_json_object(text: str) -> dict[str, Any]:
    """Parse a JSON object from model text, tolerating fences and surrounding prose."""
    cleaned = (text or "").strip()
    if cleaned.startswith("```"):
        cleaned = cleaned[3:]
        if cleaned[:4].lower() == "json":
            cleaned = cleaned[4:]
        if "```" in cleaned:
            cleaned = cleaned[: cleaned.rfind("```")]
        cleaned = cleaned.strip()
    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        start, end = cleaned.find("{"), cleaned.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise ProviderError("model did not return a JSON object")
        try:
            parsed = json.loads(cleaned[start : end + 1])
        except json.JSONDecodeError as exc:
            raise ProviderError(f"could not parse JSON from model output: {exc}") from exc
    if not isinstance(parsed, dict):
        raise ProviderError("model returned JSON that is not an object")
    return parsed


# --------------------------------------------------------------------------------------
# Adapters
# --------------------------------------------------------------------------------------
def call_openai(*, api_key: str, model: str, system_prompt: str | None, user_content: str) -> ProviderResponse:
    try:
        from openai import OpenAI
    except ImportError as exc:  # pragma: no cover - SDK is a declared dependency
        raise ProviderError(f"openai SDK unavailable: {exc}") from exc
    client = OpenAI(api_key=api_key)
    try:
        resp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt or _DEFAULT_SYSTEM},
                {"role": "user", "content": user_content},
            ],
            response_format={"type": "json_object"},
            temperature=0,
        )
    except Exception as exc:  # network / auth / quota — normalise to ProviderError
        raise ProviderError(f"OpenAI request failed: {exc}") from exc

    content = resp.choices[0].message.content if resp.choices else ""
    output = parse_json_object(content or "")
    usage = getattr(resp, "usage", None)
    cached = 0
    details = getattr(usage, "prompt_tokens_details", None)
    if details is not None:
        cached = int(getattr(details, "cached_tokens", 0) or 0)
    return ProviderResponse(
        output=output,
        input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
        output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
        cached_input_tokens=cached,
    )


def call_gemini(*, api_key: str, model: str, system_prompt: str | None, user_content: str) -> ProviderResponse:
    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:  # pragma: no cover - SDK is a declared dependency
        raise ProviderError(f"google-genai SDK unavailable: {exc}") from exc
    client = genai.Client(api_key=api_key)
    try:
        resp = client.models.generate_content(
            model=model,
            contents=user_content,
            config=types.GenerateContentConfig(
                system_instruction=system_prompt or _DEFAULT_SYSTEM,
                response_mime_type="application/json",
                temperature=0,
            ),
        )
    except Exception as exc:
        raise ProviderError(f"Gemini request failed: {exc}") from exc

    output = parse_json_object(getattr(resp, "text", "") or "")
    meta = getattr(resp, "usage_metadata", None)
    return ProviderResponse(
        output=output,
        input_tokens=int(getattr(meta, "prompt_token_count", 0) or 0),
        output_tokens=int(getattr(meta, "candidates_token_count", 0) or 0),
        cached_input_tokens=int(getattr(meta, "cached_content_token_count", 0) or 0),
    )


def call_anthropic(*, api_key: str, model: str, system_prompt: str | None, user_content: str) -> ProviderResponse:
    # System prompt carries cache_control so repeated calls in a run reuse the prompt cache.
    body = {
        "model": model,
        "max_tokens": 1024,
        "temperature": 0,
        "system": [
            {"type": "text", "text": system_prompt or _DEFAULT_SYSTEM, "cache_control": {"type": "ephemeral"}}
        ],
        "messages": [{"role": "user", "content": user_content}],
    }
    data = _http_post_json(
        "https://api.anthropic.com/v1/messages",
        body,
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
    )
    blocks = data.get("content") or []
    text = "".join(b.get("text", "") for b in blocks if isinstance(b, dict) and b.get("type") == "text")
    output = parse_json_object(text)
    usage = data.get("usage") or {}
    return ProviderResponse(
        output=output,
        input_tokens=int(usage.get("input_tokens", 0) or 0),
        output_tokens=int(usage.get("output_tokens", 0) or 0),
        cached_input_tokens=int(usage.get("cache_read_input_tokens", 0) or 0),
    )


def call_ollama(*, base_url: str, model: str, system_prompt: str | None, user_content: str) -> ProviderResponse:
    body = {
        "model": model,
        "stream": False,
        "format": "json",
        "options": {"temperature": 0},
        "messages": [
            {"role": "system", "content": system_prompt or _DEFAULT_SYSTEM},
            {"role": "user", "content": user_content},
        ],
    }
    url = base_url.rstrip("/") + "/api/chat"
    data = _http_post_json(url, body, headers={"content-type": "application/json"})
    message = data.get("message") or {}
    output = parse_json_object(message.get("content", ""))
    return ProviderResponse(
        output=output,
        input_tokens=int(data.get("prompt_eval_count", 0) or 0),
        output_tokens=int(data.get("eval_count", 0) or 0),
    )


def _http_post_json(url: str, body: dict, headers: dict[str, str]) -> dict[str, Any]:
    payload = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=_HTTP_TIMEOUT) as resp:
            raw = resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "ignore")[:300]
        raise ProviderError(f"HTTP {exc.code} from {url}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ProviderError(f"request to {url} failed: {exc}") from exc
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ProviderError(f"non-JSON response from {url}: {raw[:200]}") from exc
