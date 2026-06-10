"""Agent invocation router.

Routes an Agent Block's (role, provider, model) to the correct provider adapter and
returns a structured decision plus a token-usage event.

* ``agent_mode=mock`` (the default) returns deterministic, schema-shaped mock decisions so
  the whole graph can execute without network access.
* ``agent_mode=api`` makes a real LLM call via :mod:`app.agents.providers`, using the
  role's prompt (system instruction) and JSON Schema (output contract). If no credential is
  configured, or the call fails, or the model returns unusable JSON, the router falls back
  to the mock decision and attaches a human-readable ``note`` — the workflow never breaks
  just because a provider is unavailable.

Roles, providers and models are three separate concerns (see CLAUDE.md): the role decides
*what the agent is for*, the provider/model decide *who answers*. This router keeps that
separation — the caller passes all three plus the resolved prompt/schema.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.agents import providers, schema_check
from app.config import Settings, get_settings
from app.schemas import AgentUsageEvent
from app.services.credential_store import CredentialStore


# Fallback credential aliases when an API key is not set directly in the environment.
_API_KEY_ALIASES = {
    "openai": "OPENAI_DEFAULT",
    "gemini": "GEMINI_DEFAULT",
    "anthropic": "ANTHROPIC_DEFAULT",
}
_API_KEY_FIELDS = ("api_key", "key", "token", "secret")


@dataclass
class AgentResult:
    output: dict[str, Any]
    usage: AgentUsageEvent
    source: str  # "mock" | "api"
    note: str | None = None  # set when api mode fell back to mock, or other advisory


# Deterministic mock token footprints per role so the Usage/Cost Monitor shows realistic spread.
_MOCK_TOKENS: dict[str, tuple[int, int]] = {
    "RISK_GATE_AGENT": (1850, 320),
    "REVISION_AGENT": (1400, 260),
    "FINAL_AUTHORITY_AGENT": (2100, 410),
    "ACTIVE_MONITOR_AGENT": (1200, 180),
    "POSTMORTEM_AGENT": (1600, 540),
}


class AgentRouter:
    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def _resolve_model(self, provider: str, configured: str | None) -> str:
        if configured and configured not in {"configured_in_env", ""}:
            return configured
        return {
            "openai": self.settings.openai_model,
            "gemini": self.settings.gemini_model,
            "anthropic": self.settings.anthropic_model,
            "ollama": self.settings.ollama_model,
        }.get(provider, configured or "unknown")

    def invoke(
        self,
        *,
        role: str,
        provider: str,
        model: str | None,
        stage: str,
        payload: dict[str, Any],
        system_prompt: str | None = None,
        output_schema: dict | None = None,
        schema_name: str | None = None,
    ) -> AgentResult:
        resolved = self._resolve_model(provider, model)
        if self.settings.agent_mode != "api":
            return self._mock(role=role, provider=provider, model=resolved, stage=stage, payload=payload)

        api_key = self._api_key_for(provider)
        if provider != "ollama" and not api_key:
            return self._mock(
                role=role, provider=provider, model=resolved, stage=stage, payload=payload,
                note=f"agent_mode=api but no API credential for '{provider}'; returned a mock decision.",
            )

        try:
            content = providers.build_user_content(payload, output_schema, schema_name)
            response = self._call_provider(
                provider, model=resolved, system_prompt=system_prompt, user_content=content, api_key=api_key or "",
            )
        except providers.ProviderError as exc:
            return self._mock(
                role=role, provider=provider, model=resolved, stage=stage, payload=payload,
                note=f"{provider} call failed ({exc}); returned a mock decision.",
            )

        # Validate the live response against the role's output contract. A structurally bad
        # response (missing a required field, wrong enum/type) is not safe to send downstream,
        # so fall back to the deterministic mock decision and surface why.
        if output_schema:
            errors = schema_check.validate(response.output, output_schema)
            if errors:
                return self._mock(
                    role=role, provider=provider, model=resolved, stage=stage, payload=payload,
                    note=f"{provider} response failed output schema ({errors[0]}); returned a mock decision.",
                )

        usage = AgentUsageEvent(
            provider=provider,
            model=resolved,
            agent=role,
            stage=stage,
            input_tokens=response.input_tokens,
            output_tokens=response.output_tokens,
            total_tokens=response.input_tokens + response.output_tokens,
            cached_input_tokens=response.cached_input_tokens,
            reasoning_tokens=response.reasoning_tokens,
            billable=True,
            usage_source="provider_reported",
        )
        return AgentResult(output=response.output, usage=usage, source="api")

    def _call_provider(
        self, provider: str, *, model: str, system_prompt: str | None, user_content: str, api_key: str,
    ) -> providers.ProviderResponse:
        if provider == "openai":
            return providers.call_openai(api_key=api_key, model=model, system_prompt=system_prompt, user_content=user_content)
        if provider == "gemini":
            return providers.call_gemini(api_key=api_key, model=model, system_prompt=system_prompt, user_content=user_content)
        if provider == "anthropic":
            return providers.call_anthropic(api_key=api_key, model=model, system_prompt=system_prompt, user_content=user_content)
        if provider == "ollama":
            return providers.call_ollama(
                base_url=self.settings.ollama_base_url, model=model, system_prompt=system_prompt, user_content=user_content,
            )
        raise providers.ProviderError(f"no real adapter for provider '{provider}'")

    def _api_key_for(self, provider: str) -> str | None:
        direct = {
            "openai": self.settings.openai_api_key,
            "gemini": self.settings.gemini_api_key,
            "anthropic": self.settings.anthropic_api_key,
        }.get(provider)
        if direct:
            return direct
        alias = _API_KEY_ALIASES.get(provider)
        if not alias:
            return None
        try:
            values = CredentialStore().values(alias)
        except Exception:
            return None
        for field in _API_KEY_FIELDS:
            if values.get(field):
                return values[field]
        return None

    def _mock(
        self, *, role: str, provider: str, model: str, stage: str, payload: dict[str, Any], note: str | None = None,
    ) -> AgentResult:
        in_tok, out_tok = _MOCK_TOKENS.get(role, (900, 200))
        usage = AgentUsageEvent(
            provider=provider,
            model=model,
            agent=role,
            stage=stage,
            input_tokens=in_tok,
            output_tokens=out_tok,
            total_tokens=in_tok + out_tok,
            billable=False,
            usage_source="mock",
        )
        output = self._mock_output(role, payload)
        return AgentResult(output=output, usage=usage, source="mock", note=note)

    def _mock_output(self, role: str, payload: dict[str, Any]) -> dict[str, Any]:
        setup = _find_setup(payload)
        forced = None
        if isinstance(setup, dict):
            forced = setup.get("mock_decision") or setup.get("force_decision")

        if role == "RISK_GATE_AGENT":
            decision = forced or "PASS"
            return {
                "decision": decision,
                "risk_score": 0.27 if decision == "PASS" else 0.82,
                "reasons": _veto_reasons(decision),
                "checked": ["liquidity", "structure", "risk_reward", "session_timing"],
            }
        if role == "REVISION_AGENT":
            revised = dict(setup) if isinstance(setup, dict) else {}
            revised["revised"] = True
            revised["size_multiplier"] = 0.5
            return {"revised_setup": revised, "notes": "Reduced size and tightened invalidation per soft-wait guidance."}
        if role == "FINAL_AUTHORITY_AGENT":
            decision = forced if forced in {"PASS", "SIZE_DOWN_ONLY", "HARD_VETO"} else "PASS"
            if decision == "HARD_VETO":
                decision = "REJECT"  # final authority does not hard-veto; it rejects
            return {
                "decision": decision,
                "confidence": 0.78,
                "reasons": ["Setup aligns with higher-timeframe bias and risk policy."],
            }
        if role == "ACTIVE_MONITOR_AGENT":
            # In a simulated monitoring loop the engine injects _monitor_ctx with the
            # closed-candle index/total. The thesis holds until the final closed candle,
            # at which point the position is closed (deterministic so the loop terminates).
            ctx = payload.get("_monitor_ctx") if isinstance(payload, dict) else None
            index = (ctx or {}).get("index")
            total = (ctx or {}).get("total")
            closing = isinstance(index, int) and isinstance(total, int) and index >= total - 1
            if closing:
                return {
                    "action": "CLOSE",
                    "position_closed": True,
                    "outcome": "win",
                    "pnl_r": 1.8,
                    "reasons": ["Take-profit objective reached on closed candle; flattening position."],
                }
            return {
                "action": "HOLD",
                "position_closed": False,
                "reasons": ["Thesis intact; no closed-candle invalidation."],
            }
        if role == "POSTMORTEM_AGENT":
            return {
                "summary": "Trade closed; recording outcome for runtime memory.",
                "outcome": "win",
                "pnl_r": 1.8,
                "tags": ["mock", "closed_candle_exit"],
            }
        return {"result": "ok"}


def _find_setup(payload: dict[str, Any]) -> Any:
    for key in ("setup", "validated_setup", "revised_setup", "proposal"):
        if isinstance(payload.get(key), dict):
            return payload[key]
    return payload


def _veto_reasons(decision: str) -> list[str]:
    return {
        "PASS": ["Clean liquidity sweep + displacement; risk/reward acceptable."],
        "SOFT_WAIT": ["Structure valid but entry premature; await confirmation."],
        "SIZE_DOWN_ONLY": ["Valid setup with elevated risk; reduce size."],
        "HARD_VETO": ["Setup violates non-negotiable risk rule; not revisable."],
    }.get(decision, ["Evaluated."])
