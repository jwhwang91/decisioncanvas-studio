from __future__ import annotations

from datetime import UTC, datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class EdgeType(str, Enum):
    DATA = "data"
    CONTROL = "control"


class PortDirection(str, Enum):
    INPUT = "input"
    OUTPUT = "output"


class PortDefinition(BaseModel):
    id: str
    label: str
    data_type: str
    direction: PortDirection
    required: bool = False


class CanvasPosition(BaseModel):
    x: float
    y: float


class CanvasSize(BaseModel):
    width: float = Field(default=260, ge=180, le=760)
    height: float = Field(default=120, ge=64, le=640)


class WorkflowNode(BaseModel):
    id: str
    type: str
    label: str
    category: str
    position: CanvasPosition
    size: CanvasSize | None = None
    inputs: list[PortDefinition] = Field(default_factory=list)
    outputs: list[PortDefinition] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)


class EdgeRouting(BaseModel):
    mode: Literal["auto", "manual"] = "manual"
    escape_x: float | None = None
    bus_y: float | None = None
    branch_x: float | None = None
    feedback_lane_y: float | None = None


class WorkflowEdge(BaseModel):
    id: str
    source: str
    source_port: str
    target: str
    target_port: str
    edge_type: EdgeType
    label: str | None = None
    condition: dict[str, Any] | None = None
    routing: EdgeRouting | None = None


class WorkflowManifest(BaseModel):
    product: str = "DecisionCanvas Studio"
    id: str
    name: str
    version: str = "1.0.0"
    domain: str
    description: str
    entrypoint: str
    execution_mode: Literal["manual", "paper", "live"] = "manual"
    template: bool = True
    provider_roles: dict[str, str] = Field(default_factory=dict)
    safety_notes: list[str] = Field(default_factory=list)


class WorkflowDefinition(BaseModel):
    manifest: WorkflowManifest
    nodes: list[WorkflowNode]
    edges: list[WorkflowEdge]
    dashboard: dict[str, Any] = Field(default_factory=dict)
    resources: dict[str, Any] = Field(default_factory=dict)


class ValidationIssue(BaseModel):
    severity: Literal["error", "warning", "info"]
    code: str
    message: str
    node_id: str | None = None
    edge_id: str | None = None


class WorkflowValidationResponse(BaseModel):
    workflow_id: str
    valid: bool
    errors: list[ValidationIssue] = Field(default_factory=list)
    warnings: list[ValidationIssue] = Field(default_factory=list)
    compiled_order: list[str] = Field(default_factory=list)
    validated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class WorkflowSaveResponse(BaseModel):
    workflow_id: str
    saved_path: str
    validation: WorkflowValidationResponse
