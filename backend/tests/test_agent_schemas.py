"""Agent output-schema contract + simulation-flow conformance.

Guarantees that (1) every agent block declares an output schema, (2) the mock/simulation
path produces output that satisfies each role's wired schema, and (3) a live response that
violates the schema is rejected and falls back to the mock decision.
"""
import json

from app.agents import providers, schema_check
from app.agents.router import AgentRouter
from app.config import Settings
from app.workflow_engine.runtime import RuntimeEvent, WorkflowRunRequest, run_workflow
from app.workflow_engine.templates import load_template, resolve_template_resource

import asyncio

TEMPLATE = "trading_ict_manual_gate"
SETUP = {"symbol": "GRASSUSDT", "side": "long"}


def _wired_schemas() -> dict[str, dict]:
    wf = load_template(TEMPLATE)
    return {
        n.config["role"]: json.loads(resolve_template_resource(wf.manifest.id, n.config["schema"]))
        for n in wf.nodes
        if n.type == "agent" and n.config.get("schema")
    }


def test_every_agent_block_declares_an_output_schema() -> None:
    wf = load_template(TEMPLATE)
    missing = [n.config.get("role") or n.id for n in wf.nodes
               if n.type == "agent" and not n.config.get("schema")]
    assert not missing, f"agent blocks missing an output schema: {missing}"


def test_validator_flags_structural_problems() -> None:
    schema = {"type": "object", "required": ["decision"],
              "properties": {"decision": {"type": "string", "enum": ["PASS", "HARD_VETO"]}}}
    assert schema_check.validate({"decision": "PASS"}, schema) == []
    assert schema_check.validate({}, schema)                  # missing required
    assert schema_check.validate({"decision": "MAYBE"}, schema)  # bad enum
    assert schema_check.validate({"decision": 1}, schema)        # bad type
    # Extra properties are advisory by default (real models add fields).
    assert schema_check.validate({"decision": "PASS", "extra": 1}, schema) == []


def test_mock_simulation_outputs_conform_to_wired_schemas() -> None:
    schemas = _wired_schemas()
    router = AgentRouter(Settings(agent_mode="mock"))

    def out_for(role: str, payload: dict) -> dict:
        return router.invoke(role=role, provider="openai", model=None, stage="t",
                             payload=payload, output_schema=schemas[role]).output

    for role in ("RISK_GATE_AGENT", "REVISION_AGENT", "FINAL_AUTHORITY_AGENT", "POSTMORTEM_AGENT"):
        out = out_for(role, {"setup": SETUP})
        assert schema_check.validate(out, schemas[role]) == [], f"{role} mock output violates its schema"

    # Monitor must conform both mid-position (HOLD) and on the final closed candle (CLOSE).
    for ctx in ({"index": 0, "total": 3}, {"index": 2, "total": 3}):
        out = out_for("ACTIVE_MONITOR_AGENT", {"setup": SETUP, "_monitor_ctx": ctx})
        assert schema_check.validate(out, schemas["ACTIVE_MONITOR_AGENT"]) == []


def test_full_simulation_run_completes_with_monitoring() -> None:
    # End-to-end mock simulation (incl. closed-candle monitoring) must run cleanly with the
    # schemas wired — no agent block blocks or errors on its own output contract.
    wf = load_template(TEMPLATE)
    req = WorkflowRunRequest(
        workflow=wf,
        runtime_inputs={"setup_input": {**SETUP, "mock_decision": "PASS"}},
        auto_approve_paper=True, step_delay_ms=0, simulate_candles=3, agent_mode="mock",
    )

    async def collect() -> list[RuntimeEvent]:
        return [e async for e in run_workflow(req)]

    events = asyncio.run(collect())
    kinds = {(e.node_id, e.kind) for e in events}
    assert any(k == "run_completed" for _, k in kinds)
    # Monitor → postmortem actually executed under simulation.
    assert ("monitor_agent", "node_completed") in kinds
    assert ("postmortem_agent", "node_completed") in kinds


def test_live_response_failing_schema_falls_back_to_mock(monkeypatch) -> None:
    schema = {"type": "object", "required": ["decision"],
              "properties": {"decision": {"type": "string", "enum": ["PASS", "HARD_VETO"]}}}

    def fake_call_openai(**_kwargs) -> providers.ProviderResponse:
        return providers.ProviderResponse(output={"decision": "DEFINITELY_MAYBE"}, input_tokens=10, output_tokens=5)

    monkeypatch.setattr(providers, "call_openai", fake_call_openai)
    router = AgentRouter(Settings(agent_mode="api", openai_api_key="test-key"))
    result = router.invoke(role="RISK_GATE_AGENT", provider="openai", model="gpt-4o", stage="t",
                           payload={"setup": SETUP}, output_schema=schema)

    assert result.source == "mock"
    assert "failed output schema" in (result.note or "")
    assert result.output["decision"] in {"PASS", "SOFT_WAIT", "SIZE_DOWN_ONLY", "HARD_VETO"}
