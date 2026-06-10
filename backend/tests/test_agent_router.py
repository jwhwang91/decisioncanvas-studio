"""Router behaviour across mock and real (api) modes.

No real network calls are made: the real-adapter path is exercised by monkeypatching the
provider function, so these tests stay hermetic.
"""
from __future__ import annotations

import pytest

from app.agents import providers
from app.agents.providers import ProviderResponse, ProviderError
from app.agents.router import AgentRouter
from app.config import Settings


def _settings(**overrides) -> Settings:
    base = dict(agent_mode="mock", openai_api_key=None, gemini_api_key=None, anthropic_api_key=None)
    base.update(overrides)
    return Settings(**base)


def _invoke(router: AgentRouter, **overrides):
    kwargs = dict(role="RISK_GATE_AGENT", provider="openai", model=None, stage="risk_gate",
                  payload={"setup": {"symbol": "GRASSUSDT"}})
    kwargs.update(overrides)
    return router.invoke(**kwargs)


def test_mock_mode_returns_deterministic_mock() -> None:
    result = _invoke(AgentRouter(_settings(agent_mode="mock")))
    assert result.source == "mock"
    assert result.note is None
    assert result.output["decision"] == "PASS"
    assert result.usage.usage_source == "mock"
    assert result.usage.billable is False


def test_api_mode_without_credentials_falls_back_to_mock(monkeypatch) -> None:
    # Ensure no credential-store alias accidentally satisfies the key lookup.
    monkeypatch.setattr("app.agents.router.CredentialStore.values", lambda self, alias: {})

    result = _invoke(AgentRouter(_settings(agent_mode="api", openai_api_key=None)))
    assert result.source == "mock"
    assert result.note is not None and "no API credential" in result.note
    assert result.output["decision"] == "PASS"  # workflow still proceeds


def test_api_mode_uses_real_adapter(monkeypatch) -> None:
    captured: dict = {}

    def fake_openai(*, api_key, model, system_prompt, user_content):
        captured.update(api_key=api_key, model=model, system_prompt=system_prompt, user_content=user_content)
        return ProviderResponse(
            output={"decision": "HARD_VETO", "reason": "structural SL invalid"},
            input_tokens=1234, output_tokens=88, cached_input_tokens=200,
        )

    monkeypatch.setattr(providers, "call_openai", fake_openai)

    result = _invoke(
        AgentRouter(_settings(agent_mode="api", openai_api_key="sk-test")),
        system_prompt="You are the risk gate.",
        output_schema={"type": "object", "properties": {"decision": {"type": "string"}}},
        schema_name="gpt_veto_response.schema.json",
    )

    assert result.source == "api"
    assert result.note is None
    assert result.output["decision"] == "HARD_VETO"
    assert result.usage.usage_source == "provider_reported"
    assert result.usage.billable is True
    assert result.usage.input_tokens == 1234
    assert result.usage.total_tokens == 1234 + 88
    assert result.usage.cached_input_tokens == 200
    # The credential and resolved model were threaded through to the adapter.
    assert captured["api_key"] == "sk-test"
    assert captured["model"] == "gpt-4o"
    assert "GRASSUSDT" in captured["user_content"]


def test_api_mode_provider_error_falls_back_to_mock(monkeypatch) -> None:
    def boom(**_kwargs):
        raise ProviderError("429 rate limit")

    monkeypatch.setattr(providers, "call_openai", boom)

    result = _invoke(AgentRouter(_settings(agent_mode="api", openai_api_key="sk-test")))
    assert result.source == "mock"
    assert result.note is not None and "call failed" in result.note
    assert result.output["decision"] == "PASS"


def test_api_key_resolves_from_credential_store(monkeypatch) -> None:
    monkeypatch.setattr("app.agents.router.CredentialStore.values",
                        lambda self, alias: {"api_key": "from-store"} if alias == "OPENAI_DEFAULT" else {})
    captured: dict = {}

    def fake_openai(*, api_key, model, system_prompt, user_content):
        captured["api_key"] = api_key
        return ProviderResponse(output={"decision": "PASS"}, input_tokens=10, output_tokens=5)

    monkeypatch.setattr(providers, "call_openai", fake_openai)

    result = _invoke(AgentRouter(_settings(agent_mode="api", openai_api_key=None)))
    assert result.source == "api"
    assert captured["api_key"] == "from-store"


def test_json_parsing_tolerates_fences_and_prose() -> None:
    fenced = "```json\n{\"decision\": \"PASS\"}\n```"
    assert providers.parse_json_object(fenced) == {"decision": "PASS"}
    prose = 'Here is my answer: {"decision": "SOFT_WAIT"} — done.'
    assert providers.parse_json_object(prose) == {"decision": "SOFT_WAIT"}
    with pytest.raises(ProviderError):
        providers.parse_json_object("no json here")
