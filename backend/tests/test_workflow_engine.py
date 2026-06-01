from copy import deepcopy

from app.workflow_engine.compiler import validate_workflow
from app.workflow_engine.templates import load_template


def test_hello_agent_pipeline_template_is_valid() -> None:
    workflow = load_template("hello_agent_pipeline")
    result = validate_workflow(workflow)
    assert result.valid is True
    assert "text_input" in result.compiled_order
    assert "output_storage" in result.compiled_order


def test_compiler_rejects_control_to_data_connection() -> None:
    workflow = load_template("hello_agent_pipeline")
    broken = deepcopy(workflow)
    # Take a data edge and point its source_port to a Control port — must fail
    data_edge = next(e for e in broken.edges if e.edge_type.value == "data")
    data_edge.source_port = "next"  # Control port on text_input
    result = validate_workflow(broken)
    assert result.valid is False
    assert any(
        issue.code in ("DATA_PORT_TYPE_MISMATCH", "PORT_NOT_FOUND") for issue in result.errors
    )


def test_workflow_with_no_agent_node_emits_warning() -> None:
    workflow = load_template("hello_agent_pipeline")
    stripped = deepcopy(workflow)
    stripped.nodes = [n for n in stripped.nodes if n.type != "agent"]
    stripped.edges = [
        e for e in stripped.edges
        if e.source != "review_agent" and e.target != "review_agent"
    ]
    result = validate_workflow(stripped)
    assert any(issue.code == "NO_AGENT_NODE" for issue in result.warnings)
