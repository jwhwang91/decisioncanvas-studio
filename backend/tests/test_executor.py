import asyncio
from copy import deepcopy

from app.workflow_engine.runtime import RuntimeEvent, WorkflowRunRequest, run_workflow
from app.workflow_engine.templates import load_template


def _run(request: WorkflowRunRequest) -> list[RuntimeEvent]:
    async def collect() -> list[RuntimeEvent]:
        return [event async for event in run_workflow(request)]

    return asyncio.run(collect())


def _executed(events: list[RuntimeEvent]) -> set[str]:
    return {e.node_id for e in events if e.kind == "node_completed" and e.node_id}


def _status_of(events: list[RuntimeEvent], node_id: str) -> str | None:
    for e in events:
        if e.node_id == node_id and e.kind in {"node_completed", "node_blocked", "node_waiting", "node_skipped"}:
            return e.kind
    return None


def _ict_request(setup: dict, *, step_delay_ms: int = 0, simulate_candles: int = 0) -> WorkflowRunRequest:
    workflow = load_template("trading_ict_manual_gate")
    return WorkflowRunRequest(
        workflow=workflow,
        runtime_inputs={"setup_input": setup},
        auto_approve_paper=True,
        step_delay_ms=step_delay_ms,
        simulate_candles=simulate_candles,
    )


def _runs_of(events: list[RuntimeEvent], node_id: str) -> int:
    return sum(1 for e in events if e.node_id == node_id and e.kind == "node_running")


def _completed_payload(events: list[RuntimeEvent], node_id: str) -> dict | None:
    for e in events:
        if e.node_id == node_id and e.kind == "node_completed":
            return e.payload
    return None


def test_pass_path_reaches_paper_executor() -> None:
    events = _run(_ict_request({"symbol": "GRASSUSDT", "side": "long", "mock_decision": "PASS"}))
    completed = _executed(events)

    assert _status_of(events, "validate_setup") == "node_completed"
    assert _status_of(events, "risk_gate") == "node_completed"
    assert _status_of(events, "final_gate") == "node_completed"
    assert _status_of(events, "app_policy") == "node_completed"
    assert "paper_executor" in completed
    # PASS path must never touch the rejected log or the revision agent.
    assert _status_of(events, "rejected_log") == "node_skipped"
    assert _status_of(events, "revision_agent") == "node_skipped"
    assert any(e.kind == "run_completed" for e in events)


def test_hard_veto_only_reaches_rejected_log() -> None:
    events = _run(_ict_request({"symbol": "GRASSUSDT", "mock_decision": "HARD_VETO"}))

    assert _status_of(events, "rejected_log") == "node_completed"
    # HARD_VETO must never enter the revision path or proceed to execution.
    assert _status_of(events, "revision_agent") == "node_skipped"
    assert _status_of(events, "final_gate") == "node_skipped"
    assert _status_of(events, "paper_executor") == "node_skipped"


def test_live_executor_is_blocked_without_allow_live_orders() -> None:
    # Force the manual switch to the live route; the live executor must still be blocked.
    workflow = load_template("trading_ict_manual_gate")
    for node in workflow.nodes:
        if node.id == "execution_mode_switch":
            node.config["selected_route"] = "live_execute"
    request = WorkflowRunRequest(
        workflow=workflow,
        runtime_inputs={"setup_input": {"symbol": "GRASSUSDT", "mock_decision": "PASS"}},
        auto_approve_paper=True,
        step_delay_ms=0,
    )
    events = _run(request)
    assert _status_of(events, "live_executor") == "node_blocked"


def test_closed_candle_trigger_defers_agent_invocation() -> None:
    events = _run(_ict_request({"symbol": "GRASSUSDT", "mock_decision": "PASS"}))
    # Token guard: monitor agent must not run on a one-shot run (no closed candle event).
    assert _status_of(events, "closed_candle_trigger") == "node_waiting"
    assert _status_of(events, "monitor_agent") == "node_skipped"


def test_simulated_candles_drive_monitor_to_postmortem_and_history() -> None:
    # Opt-in closed-candle simulation: the in-position lifecycle must execute end-to-end.
    events = _run(_ict_request({"symbol": "GRASSUSDT", "mock_decision": "PASS"}, simulate_candles=3))

    # The trigger is no longer just "waiting"; it reports the simulated closed-candle events.
    assert _status_of(events, "closed_candle_trigger") == "node_completed"
    # Monitor runs once per simulated candle and closes on the final one.
    assert _runs_of(events, "monitor_agent") == 3
    assert _status_of(events, "monitor_agent") == "node_completed"
    # Close fires the rest of the lifecycle.
    assert _status_of(events, "postmortem_agent") == "node_completed"
    assert _status_of(events, "history_storage") == "node_completed"

    # Each closed candle invokes the monitor agent → one TokenUsage event each.
    monitor_usage = [e for e in events if e.kind == "agent_usage" and e.node_id == "monitor_agent"]
    assert len(monitor_usage) == 3

    # History sink captured a real, inspectable record carrying the postmortem outcome.
    record = _completed_payload(events, "history_storage")
    assert record is not None and "record" in record
    stored = record["record"]
    assert stored.get("record", {}).get("outcome") == "win"
    assert stored.get("simulated") is True


def test_simulation_does_not_run_monitor_on_hard_veto() -> None:
    # No position is ever opened on HARD_VETO, so the simulation must not invoke any agent.
    events = _run(_ict_request({"symbol": "GRASSUSDT", "mock_decision": "HARD_VETO"}, simulate_candles=3))
    assert _runs_of(events, "monitor_agent") == 0
    assert _status_of(events, "monitor_agent") == "node_skipped"
    assert _status_of(events, "postmortem_agent") == "node_skipped"
