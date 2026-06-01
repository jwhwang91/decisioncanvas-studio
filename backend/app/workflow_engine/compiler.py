from __future__ import annotations

from collections import defaultdict, deque

from app.workflow_engine.models import (
    EdgeType,
    ValidationIssue,
    WorkflowDefinition,
    WorkflowValidationResponse,
)


_DATA_TYPE_COMPATIBILITY: dict[str, set[str]] = {
    "Any": {"Any"},
    "RawArtifact": {"RawArtifact", "Any"},
    "ArtifactBundle": {"ArtifactBundle", "Any"},
    "DocumentText": {"DocumentText", "Any"},
    "StructuredJson": {"StructuredJson", "Any"},
    "SetupProposal": {"SetupProposal", "Any"},
    "MarketTimeSeries": {"MarketTimeSeries", "Any"},
    "MarketPacket": {"MarketPacket", "Any"},
    "RuntimeMemoryExtract": {"RuntimeMemoryExtract", "KnowledgeContext", "Any"},
    "KnowledgeContext": {"KnowledgeContext", "Any"},
    "GateDecision": {"GateDecision", "DecisionEvent", "Any"},
    "DecisionEvent": {"DecisionEvent", "Any"},
    "ActivePosition": {"ActivePosition", "PositionState", "Any"},
    "PositionState": {"PositionState", "ActivePosition", "Any"},
    "OrderState": {"OrderState", "Any"},
    "ApprovedExecutionPlan": {"ApprovedExecutionPlan", "GateDecision", "Any"},
    "SafetyApproval": {"SafetyApproval", "Any"},
    "HumanApproval": {"HumanApproval", "Any"},
    "OrderRequest": {"OrderRequest", "Any"},
    "OrderExecutionResult": {"OrderExecutionResult", "Any"},
    "FillRecord": {"FillRecord", "Any"},
    "PostmortemRecord": {"PostmortemRecord", "Any"},
    "AgentUsageEvent": {"AgentUsageEvent", "Any"},
    "UsageSummary": {"UsageSummary", "Any"},
    "Control": {"Control"},
}


def _port(node, port_id: str, output: bool):
    ports = node.outputs if output else node.inputs
    return next((port for port in ports if port.id == port_id), None)


def _compatible(source_type: str, target_type: str) -> bool:
    if source_type == target_type or target_type == "Any":
        return True
    return target_type in _DATA_TYPE_COMPATIBILITY.get(source_type, set())


def validate_workflow(workflow: WorkflowDefinition) -> WorkflowValidationResponse:
    errors: list[ValidationIssue] = []
    warnings: list[ValidationIssue] = []
    nodes = {node.id: node for node in workflow.nodes}

    if len(nodes) != len(workflow.nodes):
        errors.append(ValidationIssue(severity="error", code="DUPLICATE_NODE_ID", message="Node IDs must be unique."))

    connected_inputs: set[tuple[str, str]] = set()
    control_adjacency: dict[str, list[str]] = defaultdict(list)
    indegree: dict[str, int] = {node_id: 0 for node_id in nodes}

    for edge in workflow.edges:
        source = nodes.get(edge.source)
        target = nodes.get(edge.target)
        if not source or not target:
            errors.append(ValidationIssue(
                severity="error", code="EDGE_NODE_MISSING",
                message="Edge source or target node does not exist.", edge_id=edge.id,
            ))
            continue

        source_port = _port(source, edge.source_port, output=True)
        target_port = _port(target, edge.target_port, output=False)
        if not source_port or not target_port:
            errors.append(ValidationIssue(
                severity="error", code="PORT_NOT_FOUND",
                message="Edge references an unavailable source or target port.", edge_id=edge.id,
            ))
            continue

        connected_inputs.add((target.id, target_port.id))
        if edge.edge_type == EdgeType.CONTROL:
            if source_port.data_type != "Control" or target_port.data_type != "Control":
                errors.append(ValidationIssue(
                    severity="error", code="CONTROL_PORT_TYPE_MISMATCH",
                    message="Control edges must connect Control ports.", edge_id=edge.id,
                ))
            control_adjacency[source.id].append(target.id)
            indegree[target.id] += 1
        else:
            if source_port.data_type == "Control" or target_port.data_type == "Control":
                errors.append(ValidationIssue(
                    severity="error", code="DATA_PORT_TYPE_MISMATCH",
                    message="Data edges cannot connect Control ports.", edge_id=edge.id,
                ))
            elif not _compatible(source_port.data_type, target_port.data_type):
                errors.append(ValidationIssue(
                    severity="error", code="INCOMPATIBLE_DATA_PORTS",
                    message=f"Cannot connect {source_port.data_type} to {target_port.data_type}.", edge_id=edge.id,
                ))

    for node in workflow.nodes:
        for input_port in node.inputs:
            if input_port.required and (node.id, input_port.id) not in connected_inputs:
                warnings.append(ValidationIssue(
                    severity="warning", code="REQUIRED_INPUT_UNCONNECTED",
                    message=f"Required input '{input_port.label}' is not connected.", node_id=node.id,
                ))

    queue = deque([node_id for node_id, degree in indegree.items() if degree == 0])
    compiled_order: list[str] = []
    while queue:
        current = queue.popleft()
        compiled_order.append(current)
        for next_node in control_adjacency.get(current, []):
            indegree[next_node] -= 1
            if indegree[next_node] == 0:
                queue.append(next_node)

    if len(compiled_order) != len(nodes):
        errors.append(ValidationIssue(
            severity="error", code="CONTROL_CYCLE_DETECTED",
            message="Control edges contain a cycle. Monitoring loops must be configured as scheduled/re-entrant nodes, not graph cycles.",
        ))

    agent_nodes = [node for node in workflow.nodes if node.type == "agent"]
    if not agent_nodes:
        warnings.append(ValidationIssue(severity="warning", code="NO_AGENT_NODE", message="Workflow contains no Agent Block."))

    # External side effects may run only through controlled action nodes, never through arbitrary Python scripts.
    for node in workflow.nodes:
        if node.type in {"python_transform", "python_validator"} and node.config.get("external_side_effects"):
            errors.append(ValidationIssue(
                severity="error", code="CUSTOM_SCRIPT_EXECUTION_AUTHORITY_FORBIDDEN",
                message="Custom Python blocks cannot perform order submission or other external side effects. Use a controlled Action Block.", node_id=node.id,
            ))

    # A manual route switch changes the active control path only; it never authorizes execution by itself.
    for node in workflow.nodes:
        if node.type != "manual_route_switch":
            continue
        selected_route = str(node.config.get("selected_route", "results_only"))
        if selected_route not in {"results_only", "live_execute"}:
            errors.append(ValidationIssue(
                severity="error", code="MANUAL_SWITCH_INVALID_ROUTE",
                message="Manual Route Switch must select either results_only or live_execute.", node_id=node.id,
            ))
        connected = {port_id for node_id, port_id in connected_inputs if node_id == node.id}
        if "arm" not in connected:
            warnings.append(ValidationIssue(
                severity="warning", code="MANUAL_SWITCH_UNARMED",
                message="Manual Route Switch has no upstream approval/control signal connected.", node_id=node.id,
            ))
        if selected_route == "live_execute":
            warnings.append(ValidationIssue(
                severity="warning", code="MANUAL_SWITCH_LIVE_SELECTED",
                message="The manual route switch selects the live branch. This does not bypass live execution safety requirements.", node_id=node.id,
            ))

    live_actions = [node for node in workflow.nodes if node.type in {"live_exchange_executor", "emergency_exit_executor"} or (node.type == "action" and node.config.get("mode") == "live")]
    for node in live_actions:
        required_ports = {"approved_plan", "safety_allowed", "human_approved"}
        connected = {port_id for node_id, port_id in connected_inputs if node_id == node.id}
        missing = sorted(required_ports - connected)
        if missing:
            errors.append(ValidationIssue(
                severity="error", code="LIVE_ACTION_GATES_UNCONNECTED",
                message=f"Live Action Block requires connected final authority, safety and human-approval inputs: missing {', '.join(missing)}.", node_id=node.id,
            ))
        if not node.config.get("require_human_approval", True) or not node.config.get("require_safety_gate", True):
            errors.append(ValidationIssue(
                severity="error", code="LIVE_ACTION_GUARD_DISABLED",
                message="Live Action Block cannot disable human approval or application safety guard.", node_id=node.id,
            ))
        warnings.append(ValidationIssue(
            severity="warning", code="LIVE_ACTION_PRESENT",
            message="Live action exists in this workflow. Runtime remains blocked unless ALLOW_LIVE_ORDERS=true and explicit execution confirmation is supplied.", node_id=node.id,
        ))

    return WorkflowValidationResponse(
        workflow_id=workflow.manifest.id,
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        compiled_order=compiled_order if len(errors) == 0 else [],
    )
