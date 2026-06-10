"""Workflow execution engine.

Executes a :class:`WorkflowDefinition` as a real graph, honouring the project's
data-flow vs control-flow semantics:

    A block executes only when ALL required data inputs exist AND all required control
    conditions are satisfied AND policy permits.

The engine is an async generator of :class:`RuntimeEvent` objects so the API can stream
node/edge state transitions to the canvas in real time. While ``agent_mode=mock`` the
agent handlers return deterministic mock decisions (see :mod:`app.agents.router`); the
graph traversal, routing, and safety gates are real regardless of mode.

Safety invariants enforced here (see CLAUDE.md §Safety Constraints):
* ``HARD_VETO`` never enters the revision path — it routes only to the Rejected Log.
* The Live Exchange Order Executor is blocked unless the full gate chain is satisfied
  (delegated to :mod:`app.services.execution_safety`).
* Market-data refresh never invokes an LLM. The Closed Candle Trigger arms monitoring but
  defers agent invocation to a real closed-candle event (the live polling loop is a
  follow-on), so monitor/postmortem agents are reported as *waiting*, not run.
"""
from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, AsyncIterator, Literal
from uuid import uuid4

from pydantic import BaseModel, Field

from app.agents.router import AgentRouter
from app.config import get_settings
from app.exchange.market_data import DEFAULT_WINDOW, load_market_candles
from app.schemas import AgentUsageEvent
from app.services import execution_safety
from app.workflow_engine import handler_registry
from app.workflow_engine.compiler import validate_workflow
from app.workflow_engine.models import EdgeType, WorkflowDefinition, WorkflowNode


# --------------------------------------------------------------------------------------
# API contracts
# --------------------------------------------------------------------------------------
class WorkflowRunRequest(BaseModel):
    workflow: WorkflowDefinition
    runtime_inputs: dict[str, Any] = Field(default_factory=dict)  # node_id -> input payload
    human_decisions: dict[str, str] = Field(default_factory=dict)  # node_id -> "approve" | "reject"
    auto_approve_paper: bool = True  # paper-mode convenience: auto-grant human approval, logged
    step_delay_ms: int = Field(default=140, ge=0, le=2000)
    # Opt-in: simulate N closed-candle events for the in-position lifecycle after a fill.
    # 0 (default) preserves the token guard — the monitor agent never runs without a real
    # closed-candle event. Each simulated candle is one explicit closed-candle event (NOT a
    # data refresh), so the "no LLM on market refresh" invariant still holds.
    simulate_candles: int = Field(default=0, ge=0, le=20)
    # Opt-in continuous market polling. When > 0, after the one-shot decision pass the engine
    # keeps streaming refreshed market data from every ccxt_source on this interval (seconds)
    # until the client disconnects — a live, scrolling chart. This is a pure DATA refresh: it
    # never invokes an agent (token guard), so the "no LLM on market refresh" invariant holds.
    live_market_seconds: float = Field(default=0.0, ge=0.0, le=60.0)
    # Per-run override of the server's agent_mode. "api" makes real (billed) LLM calls via
    # the configured provider credentials; "mock" forces deterministic mock decisions. None
    # uses the server default (settings.agent_mode). Lets the UI flip live agents on/off
    # without editing .env or restarting.
    agent_mode: Literal["mock", "api"] | None = None


RuntimeEventKind = Literal[
    "run_started",
    "node_running",
    "node_completed",
    "node_skipped",
    "node_blocked",
    "node_waiting",
    "edge_active",
    "agent_usage",
    "log",
    "run_completed",
    "run_failed",
]


class RuntimeEvent(BaseModel):
    id: str = Field(default_factory=lambda: f"ev_{uuid4().hex[:12]}")
    ts: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    kind: RuntimeEventKind
    node_id: str | None = None
    edge_id: str | None = None
    edge_type: Literal["data", "control"] | None = None
    status: str | None = None  # RuntimeExecutionStatus for node/edge transitions
    level: Literal["system", "info", "success", "warning", "error"] = "info"
    source: str = "ENGINE"  # DATA | TRIGGER | AGENT | TOKEN | SKIP | ERROR | CONTROL | SAFETY
    message: str = ""
    payload: dict[str, Any] | None = None


# --------------------------------------------------------------------------------------
# Handler result
# --------------------------------------------------------------------------------------
@dataclass
class HandlerOutput:
    data: dict[str, Any] = field(default_factory=dict)  # output_port_id -> payload
    fire: list[str] = field(default_factory=list)  # control output_port_ids that fire
    status: str = "completed"  # completed | blocked | waiting
    summary: str = ""
    usage: AgentUsageEvent | None = None
    logs: list[tuple[str, str, str]] = field(default_factory=list)  # (level, source, message)
    result: dict[str, Any] | None = None  # surfaced in node_completed payload when there are no data outputs


# --------------------------------------------------------------------------------------
# Engine
# --------------------------------------------------------------------------------------
class _Graph:
    def __init__(self, wf: WorkflowDefinition) -> None:
        self.nodes: dict[str, WorkflowNode] = {n.id: n for n in wf.nodes}
        self.data_out: dict[tuple[str, str], list] = defaultdict(list)
        self.control_out: dict[tuple[str, str], list] = defaultdict(list)
        self.incoming_control_ports: dict[str, set[str]] = defaultdict(set)
        self.incoming_data_ports: dict[str, set[str]] = defaultdict(set)
        for e in wf.edges:
            if e.edge_type == EdgeType.CONTROL:
                self.control_out[(e.source, e.source_port)].append(e)
                self.incoming_control_ports[e.target].add(e.target_port)
            else:
                self.data_out[(e.source, e.source_port)].append(e)
                self.incoming_data_ports[e.target].add(e.target_port)


def _required_data_ports(node: WorkflowNode) -> list[str]:
    return [p.id for p in node.inputs if p.data_type != "Control" and p.required]


def _required_control_ports(node: WorkflowNode) -> list[str]:
    return [p.id for p in node.inputs if p.data_type == "Control" and p.required]


async def run_workflow(request: WorkflowRunRequest) -> AsyncIterator[RuntimeEvent]:
    settings = get_settings()
    # Per-run agent-mode override (UI "Live agents" toggle) — never mutates the cached settings.
    if request.agent_mode and request.agent_mode != settings.agent_mode:
        settings = settings.model_copy(update={"agent_mode": request.agent_mode})
    wf = request.workflow
    router = AgentRouter(settings)
    delay = request.step_delay_ms / 1000.0
    # Load package-owned block handlers (idempotent) so domain block types declared by installed
    # packages — e.g. trading_ict's closed_candle_trigger — resolve through the registry.
    handler_registry.load_package_handlers(settings.packages_dir)

    yield RuntimeEvent(
        kind="run_started",
        level="system",
        source="ENGINE",
        message=f"Run started · {wf.manifest.id} · mode={wf.manifest.execution_mode} · agent_mode={settings.agent_mode}",
        payload={"agent_mode": settings.agent_mode, "allow_live_orders": settings.allow_live_orders},
    )
    if settings.agent_mode == "api":
        yield RuntimeEvent(
            kind="log", level="warning", source="AGENT",
            message="Live agent mode ON: agent blocks make real, billed LLM calls. Blocks with no "
                    "configured provider credential fall back to a mock decision (logged per block).",
        )

    validation = validate_workflow(wf)
    if not validation.valid:
        first = validation.errors[0].message if validation.errors else "Workflow invalid."
        yield RuntimeEvent(kind="run_failed", level="error", source="ERROR", message=f"Validation failed: {first}")
        return

    graph = _Graph(wf)
    data_values: dict[tuple[str, str], Any] = {}
    control_fired: set[tuple[str, str]] = set()
    executed: set[str] = set()
    duplicate_guard: set[str] = set()
    last_out: dict[str, HandlerOutput] = {}

    # In a simulated monitoring run the closed-candle trigger and the in-position monitor
    # agent are driven by a dedicated phase AFTER the one-shot decision pass — not by the
    # main fixpoint. (The trigger's only required input is market data, which exists from
    # the start, so left in the fixpoint it would fire before any position is open.) Defer
    # them here; the phase below restores them once a fill has actually occurred.
    deferred: set[str] = set()
    monitor_node = _find_monitor_node(wf)
    if request.simulate_candles > 0 and monitor_node is not None:
        deferred.add(monitor_node.id)
        deferred.update(n.id for n in wf.nodes if n.type == "closed_candle_trigger")

    def collect_inputs(node: WorkflowNode) -> dict[str, Any]:
        gathered: dict[str, Any] = {}
        for port in node.inputs:
            if port.data_type == "Control":
                continue
            if (node.id, port.id) in data_values:
                gathered[port.id] = data_values[(node.id, port.id)]
        return gathered

    def data_ready(node: WorkflowNode) -> bool:
        return all((node.id, pid) in data_values for pid in _required_data_ports(node))

    def control_ready(node: WorkflowNode) -> bool:
        for pid in _required_control_ports(node):
            if pid not in graph.incoming_control_ports[node.id]:
                return False  # required control input with no wiring can never be satisfied
            if (node.id, pid) not in control_fired:
                return False
        return True

    def is_ready(node: WorkflowNode) -> bool:
        return (node.id not in executed and node.id not in deferred
                and data_ready(node) and control_ready(node))

    async def execute_node(
        node: WorkflowNode,
        *,
        inject: dict[str, Any] | None = None,
        rerun: bool = False,
        candle: int | None = None,
    ) -> AsyncIterator[RuntimeEvent]:
        """Run one node's handler and stream its standard events, propagating outputs.

        Shared by the main decision pass and the closed-candle monitoring phase so both
        emit identical event shapes. ``rerun`` lets the monitor agent fire once per
        simulated candle without tripping the once-only execution guard.
        """
        if not rerun:
            executed.add(node.id)
        inputs = collect_inputs(node)
        if inject:
            inputs = {**inputs, **inject}
        label = node.label if candle is None else f"{node.label} · candle {candle}"

        yield RuntimeEvent(kind="node_running", node_id=node.id, status="running",
                           level="info", source=_source_for(node), message=f"{label} · running")
        if delay:
            await asyncio.sleep(delay)

        out = _dispatch(node, inputs, request, settings, router, duplicate_guard)
        last_out["out"] = out

        for level, source, message in out.logs:
            yield RuntimeEvent(kind="log", node_id=node.id, level=level, source=source, message=message)  # type: ignore[arg-type]

        # Propagate data outputs along data edges (payload travels with the event so the
        # canvas can show what flowed from block to block when the wire is clicked).
        out_port_type = {p.id: p.data_type for p in node.outputs}
        for port_id, payload in out.data.items():
            for edge in graph.data_out.get((node.id, port_id), []):
                data_values[(edge.target, edge.target_port)] = payload
                yield RuntimeEvent(
                    kind="edge_active", edge_id=edge.id, edge_type="data",
                    status="completed", source="DATA",
                    message=f"{port_id} → {edge.target}.{edge.target_port}",
                    payload={"data_type": out_port_type.get(port_id, "Any"), "value": _json_safe(payload)},
                )

        # Fire selected control outputs along control edges.
        for port_id in out.fire:
            for edge in graph.control_out.get((node.id, port_id), []):
                control_fired.add((edge.target, edge.target_port))
                yield RuntimeEvent(kind="edge_active", edge_id=edge.id, edge_type="control",
                                   status="completed", source="TRIGGER",
                                   message=f"{port_id} ⇒ {edge.target}.{edge.target_port}")

        if out.usage is not None:
            yield RuntimeEvent(kind="agent_usage", node_id=node.id, source="TOKEN", level="info",
                               message=f"{out.usage.agent}: {out.usage.total_tokens} tokens ({out.usage.provider}/{out.usage.model})",
                               payload=out.usage.model_dump(mode="json"))

        if out.status == "blocked":
            yield RuntimeEvent(kind="node_blocked", node_id=node.id, status="blocked",
                               level="warning", source="SAFETY", message=out.summary or f"{node.label} · blocked")
        elif out.status == "waiting":
            yield RuntimeEvent(kind="node_waiting", node_id=node.id, status="waiting",
                               level="warning", source=_source_for(node), message=out.summary or f"{node.label} · waiting")
        else:
            if out.data:
                completed_payload: dict[str, Any] | None = {"outputs": _json_safe(out.data)}
            elif out.result is not None:
                completed_payload = {"record": _json_safe(out.result)}
            else:
                completed_payload = None
            yield RuntimeEvent(kind="node_completed", node_id=node.id, status="completed",
                               level="success", source=_source_for(node),
                               message=out.summary or f"{node.label} · done", payload=completed_payload)

    async def run_fixpoint() -> AsyncIterator[RuntimeEvent]:
        progressed = True
        while progressed:
            progressed = False
            ready = [graph.nodes[nid] for nid in validation.compiled_order if is_ready(graph.nodes[nid])]
            # compiled_order only ranks control-connected nodes; include the rest deterministically.
            ranked = set(validation.compiled_order)
            ready += [n for n in wf.nodes if n.id not in ranked and is_ready(n)]
            for node in ready:
                if node.id in executed:
                    continue
                progressed = True
                async for event in execute_node(node):
                    yield event

    # --- Decision pass (one-shot): import → validate → risk → route → final → approve → fill.
    async for event in run_fixpoint():
        yield event

    # --- Closed-candle monitoring phase (opt-in). Only a real/simulated closed-candle event
    #     may invoke the monitor agent (token guard); each iteration is one such event.
    if request.simulate_candles > 0 and monitor_node is not None:
        async for event in _simulate_monitoring(
            wf, monitor_node, request.simulate_candles, executed, execute_node, run_fixpoint, last_out, deferred,
        ):
            yield event

    # Anything not executed: report why (branch not taken / waiting on a deferred signal).
    for node in wf.nodes:
        if node.id in executed:
            continue
        reason = _skip_reason(node, graph, data_values, control_fired)
        yield RuntimeEvent(kind="node_skipped", node_id=node.id, status="idle",
                           level="info", source="SKIP", message=f"{node.label} · {reason}")

    # Live market feed (opt-in): keep refreshing market data until the client disconnects.
    # Pure data refresh — no agent invocation — so the run never "completes"; it streams.
    if request.live_market_seconds > 0:
        async for event in _stream_live_market(wf, graph, request):
            yield event
        return  # only reached on cancellation; no run_completed for a live stream

    yield RuntimeEvent(kind="run_completed", level="system", source="ENGINE",
                       message=f"Run finished · {len(executed)}/{len(wf.nodes)} blocks executed.")


def _find_monitor_node(wf: WorkflowDefinition) -> WorkflowNode | None:
    for node in wf.nodes:
        if node.type == "agent" and str(node.config.get("role", "")).upper() == "ACTIVE_MONITOR_AGENT":
            return node
    return None


async def _simulate_monitoring(
    wf: WorkflowDefinition,
    monitor_node: WorkflowNode,
    n_candles: int,
    executed: set[str],
    execute_node,
    run_fixpoint,
    last_out: dict[str, "HandlerOutput"],
    deferred: set[str],
) -> AsyncIterator[RuntimeEvent]:
    """Drive the in-position lifecycle over an opt-in simulated closed-candle stream.

    Runs only after a fill has actually opened a position. The monitor agent is invoked
    once per simulated closed candle (each call accrues TokenUsage, like the real loop);
    when it flattens the position its ``closed`` control fires and a final fixpoint drains
    postmortem → history. With ``simulate_candles == 0`` this phase never runs, so the
    market-refresh token guard is fully preserved.
    """
    position_node = next((n for n in wf.nodes if n.type == "position_lifecycle_monitor"), None)
    trigger_node = next((n for n in wf.nodes if n.type == "closed_candle_trigger"), None)

    if position_node is None or position_node.id not in executed:
        deferred.clear()
        yield RuntimeEvent(kind="log", node_id=monitor_node.id, level="info", source="SKIP",
                           message="No open position; closed-candle monitoring simulation skipped.")
        return

    if trigger_node is not None:
        executed.add(trigger_node.id)
        yield RuntimeEvent(kind="node_completed", node_id=trigger_node.id, status="completed",
                           level="success", source="TRIGGER",
                           message=f"{trigger_node.label} · simulating {n_candles} closed-candle event(s).")

    trigger_id = trigger_node.id if trigger_node is not None else monitor_node.id
    for i in range(n_candles):
        yield RuntimeEvent(kind="log", node_id=trigger_id, level="info", source="TRIGGER",
                           message=f"New closed candle {i + 1}/{n_candles} · invoking {monitor_node.label}.")
        async for event in execute_node(
            monitor_node, inject={"_monitor_ctx": {"index": i, "total": n_candles}}, rerun=True, candle=i + 1,
        ):
            yield event
        out = last_out.get("out")
        if out is not None and "closed" in out.fire:
            break
    executed.add(monitor_node.id)

    # The monitor's final run fired `closed`; postmortem → history are now reachable.
    deferred.clear()
    async for event in run_fixpoint():
        yield event


def _source_for(node: WorkflowNode) -> str:
    return {
        "agent": "AGENT",
        "router": "CONTROL",
        "safety_gate": "SAFETY",
        "closed_candle_trigger": "TRIGGER",
        "manual_route_switch": "CONTROL",
    }.get(node.type, "ENGINE")


def _skip_reason(node: WorkflowNode, graph: _Graph, data_values, control_fired) -> str:
    if node.type in {"closed_candle_trigger", "live_exchange_executor"}:
        return "not on the executed path"
    missing_ctrl = [p.id for p in node.inputs
                    if p.data_type == "Control" and p.required and (node.id, p.id) not in control_fired]
    if missing_ctrl:
        return f"control gate not fired ({', '.join(missing_ctrl)})"
    missing_data = [p.id for p in node.inputs
                    if p.data_type != "Control" and p.required and (node.id, p.id) not in data_values]
    if missing_data:
        return f"required input missing ({', '.join(missing_data)})"
    return "branch not taken"


def _json_safe(value: Any) -> Any:
    try:
        import json
        json.dumps(value)
        return value
    except (TypeError, ValueError):
        return {"_repr": str(value)}


# --------------------------------------------------------------------------------------
# Per-node-type handlers
# --------------------------------------------------------------------------------------
def _dispatch(node, inputs, request, settings, router, duplicate_guard) -> HandlerOutput:
    handler = handler_registry.get(node.type) or _handle_passthrough
    return handler(node, inputs, request, settings, router, duplicate_guard)


def _control_outputs(node: WorkflowNode) -> list[str]:
    return [p.id for p in node.outputs if p.data_type == "Control"]


def _handle_passthrough(node, inputs, request, settings, router, dup) -> HandlerOutput:
    """Linear blocks (knowledge, memory, sinks, visualization): pass data, fire all control outputs."""
    data = {p.id: inputs.get(p.id, {"block": node.type, "mock": True})
            for p in node.outputs if p.data_type != "Control"}
    return HandlerOutput(data=data, fire=_control_outputs(node), summary=f"{node.label} · done")


def _handle_knowledge_base(node, inputs, request, settings, router, dup) -> HandlerOutput:
    """Load a Knowledge Base block's own file collection and emit it as KnowledgeContext.

    Each Knowledge Base block owns a distinct ``collection_id`` (its uploads live under
    ``knowledge_uploads/<collection_id>/``), so two blocks wired to two agents carry
    different files. The concatenated text is folded into the connected agent's system
    prompt in :func:`_handle_agent`.
    """
    from app.services.knowledge_library import KnowledgeLibrary

    collection_id = str(node.config.get("collection_id", "shared_knowledge"))
    try:
        payload = KnowledgeLibrary().read(collection_id)
    except ValueError as exc:
        return HandlerOutput(status="blocked", summary=f"Knowledge base error: {exc}",
                             logs=[("error", "ERROR", f"Knowledge collection '{collection_id}': {exc}")])

    data = {p.id: payload for p in node.outputs if p.data_type != "Control"}
    sources = payload["sources"]
    logs: list[tuple[str, str, str]] = [
        ("info", "DATA", f"Knowledge '{collection_id}': {len(sources)} file(s), {payload['char_count']} chars loaded."),
    ]
    if payload["unavailable"]:
        logs.append(("warning", "DATA",
                     f"Skipped (needs Document Parser / unreadable): {', '.join(payload['unavailable'])}"))
    return HandlerOutput(data=data, fire=_control_outputs(node),
                         summary=f"Knowledge loaded · {len(sources)} file(s)", logs=logs)


def _handle_human_input(node, inputs, request, settings, router, dup) -> HandlerOutput:
    payload = request.runtime_inputs.get(node.id)
    source = "runtime input"
    if payload is None:
        raw = node.config.get("sample_payload")
        if isinstance(raw, str) and raw.strip():
            import json
            try:
                payload = json.loads(raw)
                source = "sample_payload"
            except json.JSONDecodeError:
                payload = None
    if payload is None:
        payload = {"symbol": "GRASSUSDT", "side": "long", "entry": 0.0, "mock": True}
        source = "default stub"
    data = {p.id: payload for p in node.outputs if p.data_type != "Control"}
    return HandlerOutput(data=data, fire=_control_outputs(node),
                         summary=f"Imported external setup ({source})",
                         logs=[("info", "DATA", f"External proposal ingested from {source} (treated as untrusted).")])


def _handle_schema_validator(node, inputs, request, settings, router, dup) -> HandlerOutput:
    setup = inputs.get("setup")
    if not isinstance(setup, dict):
        return HandlerOutput(status="blocked", summary="Schema validation failed: no object payload.",
                             logs=[("error", "ERROR", "Setup payload is not a JSON object.")])
    data = {p.id: setup for p in node.outputs if p.data_type != "Control"}
    return HandlerOutput(data=data, fire=_control_outputs(node), summary="Setup JSON validated.")


def _handle_agent(node, inputs, request, settings, router, dup) -> HandlerOutput:
    role = str(node.config.get("role", node.id.upper()))
    provider = str(node.config.get("provider", "openai"))
    model = node.config.get("model")

    blocked_if = node.config.get("blocked_if") or []
    incoming_decision = inputs.get("decision")
    if isinstance(incoming_decision, dict) and incoming_decision.get("decision") in blocked_if:
        # Defense-in-depth: HARD_VETO must never reach the revision agent.
        return HandlerOutput(status="blocked",
                             summary=f"{node.label} blocked: upstream decision {incoming_decision.get('decision')}.",
                             logs=[("warning", "SAFETY", "Agent invocation suppressed by blocked_if policy.")])

    system_prompt, output_schema, schema_name = _resolve_agent_resources(node, request)

    # Fold any wired KnowledgeContext (this agent's own Knowledge Base block[s]) into the
    # system prompt so the model treats it as authoritative instructions/context.
    knowledge_text, knowledge_sources = _collect_knowledge(node, inputs)
    if knowledge_text:
        system_prompt = _augment_prompt_with_knowledge(system_prompt, knowledge_text)

    result = router.invoke(
        role=role, provider=provider, model=model, stage=node.id, payload=inputs,
        system_prompt=system_prompt, output_schema=output_schema, schema_name=schema_name,
    )

    # Deterministic regime overlay (server-side, conservative-only). Applied to gate agents
    # flagged with ``regime_overlay`` in their config; conditions LONG exposure on the
    # classified market regime without a blanket long ban.
    overlay_logs = _apply_regime_overlay(node, inputs, result.output)
    decision = result.output.get("decision")

    data: dict[str, Any] = {}
    for port in node.outputs:
        if port.data_type == "Control":
            continue
        if port.data_type == "AgentUsageEvent":
            data[port.id] = result.usage.model_dump(mode="json")
        elif port.id in {"decision"}:
            data[port.id] = result.output
        elif port.id in {"revised_setup"}:
            data[port.id] = result.output.get("revised_setup", result.output)
        elif port.id in {"record"}:
            data[port.id] = result.output
        else:
            data[port.id] = result.output

    fire = _agent_control_fire(node, result.output, decision)
    origin = "live" if result.source == "api" else "mock"
    summary = f"{role}: {decision}" if decision else f"{role} evaluated."
    logs: list[tuple[str, str, str]] = [("info", "AGENT", f"{summary} · {origin} {provider}")]
    logs.extend(overlay_logs)
    if knowledge_text:
        applied = "applied to system prompt" if result.source == "api" else "attached (system prompt unused in mock mode)"
        logs.append(("info", "AGENT",
                     f"Knowledge injected from {len(knowledge_sources)} file(s) [{', '.join(knowledge_sources)}] · {applied}."))
    if result.note:
        logs.append(("warning", "AGENT", result.note))
    return HandlerOutput(data=data, fire=fire, usage=result.usage, summary=summary, logs=logs)


def _apply_regime_overlay(node: WorkflowNode, inputs: dict[str, Any], output: dict[str, Any]) -> list[tuple[str, str, str]]:
    """Apply the deterministic regime policy to a gate agent's decision, in place.

    Enabled per-node via ``config.regime_overlay``. The overlay is conservative-only:
    * RISK_OFF + LONG  → override the decision to a terminal veto (HARD_VETO at the risk
      gate; REJECT at the final authority) so it routes to the rejected log, never execution.
    * UNKNOWN + LONG   → leave the decision untouched (preserves PASS routing — no revision
      loop) but stamp ``regime_size_factor`` so the executor reduces size.
    * otherwise        → annotate only.
    The regime label / action / size factor are always stamped onto the decision payload so
    they flow to the safety gate, the executor, and the run console / ledger record.
    """
    if not node.config.get("regime_overlay") or not isinstance(output, dict):
        return []
    from app.services import execution_safety
    from app.services.regime_classifier import merge_context

    setup = inputs.get("setup") if isinstance(inputs.get("setup"), dict) else {}
    packet = inputs.get("packet") if isinstance(inputs.get("packet"), dict) else {}
    direction = (setup.get("direction") or setup.get("side") or output.get("direction") or "")
    context = merge_context(setup, packet)
    policy = execution_safety.evaluate_regime_policy(direction=direction, context=context)

    output["regime"] = policy.regime
    output["regime_action"] = policy.action
    output["regime_size_factor"] = policy.size_factor

    label = (direction or "—").upper()
    suffix = f" (size ×{policy.size_factor:g})" if policy.action == execution_safety.REGIME_SIZE_DOWN else ""
    logs: list[tuple[str, str, str]] = [
        ("info", "SAFETY", f"Regime policy · {label} · {policy.regime} → {policy.action}{suffix}"),
    ]
    if policy.action == execution_safety.REGIME_VETO:
        prior = output.get("decision")
        # Final authority rejects; the initial risk gate hard-vetoes. Both are terminal and
        # non-executable, so neither reaches the executor.
        terminal = "REJECT" if set(node.config.get("executable_decisions") or []) else "HARD_VETO"
        if prior != terminal:
            output["decision"] = terminal
            output["is_revisable"] = False
            reasons = output.get("reasons")
            output["reasons"] = (reasons if isinstance(reasons, list) else []) + policy.reasons
            logs.append(("warning", "SAFETY",
                         f"Regime override: {prior} → {terminal} ({policy.reasons[0]})"))
    return logs


def _collect_knowledge(node: WorkflowNode, inputs: dict[str, Any]) -> tuple[str, list[str]]:
    """Concatenate text from every wired KnowledgeContext input port on this agent."""
    parts: list[str] = []
    sources: list[str] = []
    for port in node.inputs:
        if port.data_type != "KnowledgeContext":
            continue
        payload = inputs.get(port.id)
        if not isinstance(payload, dict):
            continue
        text = payload.get("knowledge_text")
        if isinstance(text, str) and text.strip():
            parts.append(text.strip())
            found = payload.get("sources")
            if isinstance(found, list):
                sources.extend(str(name) for name in found)
    return "\n\n".join(parts), sources


def _augment_prompt_with_knowledge(system_prompt: str | None, knowledge_text: str) -> str:
    block = (
        "REFERENCE KNOWLEDGE (authoritative context provided to you; use it when forming "
        "your decision):\n" + knowledge_text
    )
    base = (system_prompt or "").strip()
    return f"{base}\n\n{block}" if base else block


def _resolve_agent_resources(node: WorkflowNode, request) -> tuple[str | None, dict | None, str | None]:
    """Load this agent's prompt (system instruction) and JSON Schema (output contract).

    Both are template-relative paths in ``node.config`` (``prompt`` / ``schema``). They are
    only needed for real ``agent_mode=api`` calls; in mock mode missing files are harmless.
    """
    import json as _json

    from app.workflow_engine.templates import resolve_template_resource

    template_id = request.workflow.manifest.id
    system_prompt = None
    prompt_ref = node.config.get("prompt")
    if isinstance(prompt_ref, str) and prompt_ref:
        system_prompt = resolve_template_resource(template_id, prompt_ref)

    output_schema = None
    schema_name = None
    schema_ref = node.config.get("schema")
    if isinstance(schema_ref, str) and schema_ref:
        schema_name = schema_ref.rsplit("/", 1)[-1]
        raw = resolve_template_resource(template_id, schema_ref)
        if raw:
            try:
                output_schema = _json.loads(raw)
            except _json.JSONDecodeError:
                output_schema = None
    return system_prompt, output_schema, schema_name


def _agent_control_fire(node, output, decision) -> list[str]:
    ctrl = _control_outputs(node)
    executable = set(node.config.get("executable_decisions") or [])
    # Final Authority: only fire its approval control on an executable decision.
    if executable:
        if decision in executable:
            return ctrl
        return []
    # Active Monitor: only fire "closed" when the position actually closed.
    if "closed" in ctrl:
        return ["closed"] if output.get("position_closed") else []
    return ctrl


def _handle_router(node, inputs, request, settings, router, dup) -> HandlerOutput:
    decision_obj = inputs.get("decision") or {}
    decision = decision_obj.get("decision") if isinstance(decision_obj, dict) else None
    routes = node.config.get("routes") or {}

    # Map the decision to the matching control output port by label/semantics.
    fire: list[str] = []
    port_by_label = {p.label.upper(): p.id for p in node.outputs if p.data_type == "Control"}
    if decision == "HARD_VETO":
        fire = [port_by_label.get("HARD_VETO", "hard_veto")]
    elif decision in {"SOFT_WAIT", "SIZE_DOWN_ONLY"}:
        fire = [port_by_label.get("REVISABLE", "revisable")]
    elif decision == "PASS":
        fire = [port_by_label.get("PASS", "pass")]

    data = {p.id: {"decision": decision, "routed_to": routes.get(decision)}
            for p in node.outputs if p.data_type != "Control"}
    log = ("warning" if decision == "HARD_VETO" else "info", "CONTROL",
           f"Veto router: {decision} → {routes.get(decision, 'no route')}")
    return HandlerOutput(data=data, fire=[f for f in fire if f], summary=f"Routed {decision}", logs=[log])


def _handle_safety_gate(node, inputs, request, settings, router, dup) -> HandlerOutput:
    result = execution_safety.evaluate_application_safety(final_decision=inputs.get("decision"))
    if result.allowed:
        return HandlerOutput(fire=_control_outputs(node), summary="Application safety gate: ALLOWED",
                             logs=[("success", "SAFETY", result.reasons[0])])
    return HandlerOutput(status="blocked", summary="Application safety gate: BLOCKED",
                         logs=[("warning", "SAFETY", result.reasons[0])])


def _handle_human_approval(node, inputs, request, settings, router, dup) -> HandlerOutput:
    decision = request.human_decisions.get(node.id)
    if decision is None and request.auto_approve_paper and request.workflow.manifest.execution_mode != "live":
        decision = "approve"
        auto_note = "Auto-approved for paper simulation (no live orders). Interactive approval UI is a follow-on."
    else:
        auto_note = None

    if decision != "approve":
        return HandlerOutput(status="waiting",
                             summary="Awaiting explicit human execution confirmation.",
                             logs=[("warning", "CONTROL", "Human approval pending; downstream execution halted.")])

    plan = {"approved": True, "setup": inputs.get("setup"), "final_decision": inputs.get("final_decision")}
    data = {p.id: plan for p in node.outputs if p.data_type != "Control"}
    logs = [("success", "CONTROL", "Human approval granted.")]
    if auto_note:
        logs.append(("info", "CONTROL", auto_note))
    return HandlerOutput(data=data, fire=_control_outputs(node), summary="Human approval granted.", logs=logs)


def _handle_manual_route_switch(node, inputs, request, settings, router, dup) -> HandlerOutput:
    selected = str(node.config.get("selected_route", "results_only"))
    fire = ["live_execute"] if selected == "live_execute" else ["results_only"]
    return HandlerOutput(fire=fire, summary=f"Execution route: {selected}",
                         logs=[("info", "CONTROL", f"Manual route switch set to {selected}.")])


def _handle_storage(node, inputs, request, settings, router, dup) -> HandlerOutput:
    """Ledger / history sink. Builds a structured record from its inputs and emits it.

    The record is surfaced on the run stream (inspectable on the canvas) and is the unit a
    real archive writer would persist. To honour CLAUDE.md — the user's ``data/`` history is
    never overwritten — this handler does not rewrite the on-disk history archive; durable
    persistence to the append-only ledgers is a deliberately separate, out-of-band step.
    """
    record: dict[str, Any] = {k: v for k, v in inputs.items() if v is not None}
    record["recorded_by"] = node.id
    record["mode"] = request.workflow.manifest.execution_mode
    record["simulated"] = request.simulate_candles > 0 or settings.demo_mode
    data = {p.id: record for p in node.outputs if p.data_type != "Control"}
    return HandlerOutput(
        data=data, fire=_control_outputs(node), result=record,
        summary=f"{node.label} · record stored",
        logs=[("success", "DATA", f"{node.label}: record captured (in-memory ledger; real archive not overwritten).")],
    )


async def _stream_live_market(wf: WorkflowDefinition, graph: "_Graph",
                              request: WorkflowRunRequest) -> AsyncIterator[RuntimeEvent]:
    """Continuously refresh every market-data source until the client disconnects.

    DATA-only: re-fetches real read-only OHLCV and emits ``edge_active`` on each source's
    ``MarketTimeSeries`` data edges. No agent node is ever executed here, preserving the CLAUDE.md
    token guard ("no LLM on market refresh"). Because the exchange returns proper candles for the
    configured timeframe, only the current (forming) candle updates between refreshes and a new
    candle appears only when the timeframe boundary actually rolls — no fabricated bars.

    Sources are selected by output *contract* (any node emitting ``MarketTimeSeries``), not by a
    package-specific node type — the core engine stays domain-agnostic.
    """
    settings = get_settings()
    interval = request.live_market_seconds
    feeds: list[dict[str, Any]] = []
    for node in wf.nodes:
        series_ports = [p.id for p in node.outputs if p.data_type == "MarketTimeSeries"]
        edges = [e for pid in series_ports for e in graph.data_out.get((node.id, pid), [])]
        if not edges:
            continue
        feeds.append({
            "node": node, "edges": edges,
            "symbol": node.config.get("symbol", "GRASSUSDT"),
            "timeframe": node.config.get("timeframe", "1h"),
            "window": int(node.config.get("preview_candles", DEFAULT_WINDOW) or DEFAULT_WINDOW),
        })
    if not feeds:
        return

    yield RuntimeEvent(kind="log", source="DATA", level="info",
                       message=f"Live market feed active · refreshing every {interval:g}s (read-only, no LLM calls).")
    for feed in feeds:
        yield RuntimeEvent(kind="node_running", node_id=feed["node"].id, status="running",
                           level="info", source="DATA", message=f"{feed['node'].label} · live feed")

    while True:
        await asyncio.sleep(interval)
        for feed in feeds:
            # Real fetch runs in a thread so it never blocks the event loop.
            candles, source_label, _log = await asyncio.to_thread(
                load_market_candles, feed["symbol"], feed["timeframe"], feed["window"], settings,
            )
            series = {"symbol": feed["symbol"], "timeframe": feed["timeframe"],
                      "candles": candles, "live": True, "source": source_label,
                      "mock": source_label != "binance"}
            for edge in feed["edges"]:
                yield RuntimeEvent(
                    kind="edge_active", edge_id=edge.id, edge_type="data",
                    status="running", source="DATA",
                    message=f"live · {feed['symbol']} {feed['timeframe']} ({source_label})",
                    payload={"data_type": "MarketTimeSeries", "value": _json_safe(series)},
                )


# Core (generic, package-agnostic) block handlers only. All trading-domain handlers
# (ccxt_source, paper/live executors, position lifecycle, closed_candle_trigger) now live in
# the trading_ict package (packages/trading_ict/blocks/handlers.py) and register via the handler
# registry at run start. The core engine no longer contains ICT-specific block behavior.
for _block_type, _handler in {
    "knowledge_base": _handle_knowledge_base,
    "human_input": _handle_human_input,
    "schema_validator": _handle_schema_validator,
    "agent": _handle_agent,
    "router": _handle_router,
    "safety_gate": _handle_safety_gate,
    "human_approval": _handle_human_approval,
    "manual_route_switch": _handle_manual_route_switch,
    "storage": _handle_storage,
}.items():
    handler_registry.register(_block_type, _handler)
