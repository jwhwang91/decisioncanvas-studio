from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal
from uuid import uuid4

from pydantic import BaseModel, Field


class AgentUsageEvent(BaseModel):
    """Provider-reported token usage for one model invocation.

    Pricing is intentionally not hardcoded here. The visual Usage / Cost Monitor
    estimates spend using the workflow's configured per-model pricing table.
    """

    id: str = Field(default_factory=lambda: f"usage_{uuid4().hex[:12]}")
    provider: str
    model: str
    agent: str
    stage: str
    input_tokens: int = Field(default=0, ge=0)
    output_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    cached_input_tokens: int = Field(default=0, ge=0)
    reasoning_tokens: int = Field(default=0, ge=0)
    billable: bool = False
    usage_source: Literal["provider_reported", "mock", "unavailable"] = "unavailable"
    captured_at: str = Field(default_factory=lambda: datetime.now(UTC).isoformat())
    note: str = "Costs are estimated in the Usage / Cost Monitor from configured prices."


class Annotation(BaseModel):
    id: str
    symbol: str
    time: int
    timeframe: str
    type: str
    price: float | None = None
    severity: Literal["info", "success", "warning", "danger"] = "info"
    label: str
    message: str


class ResourceStatus(BaseModel):
    agent_mode: str
    demo_mode: bool
    openai_configured: bool
    gemini_configured: bool
    anthropic_configured: bool
    ollama_configured: bool
    packages_loaded: int


class CredentialUpsertRequest(BaseModel):
    alias: str = Field(min_length=2, max_length=80, pattern=r"^[A-Z0-9_\-]+$")
    provider: str = Field(min_length=2, max_length=80, pattern=r"^[a-zA-Z0-9_\-]+$")
    values: dict[str, str] = Field(default_factory=dict)


class CredentialSummary(BaseModel):
    alias: str
    provider: str
    configured: bool
    configured_fields: list[str] = Field(default_factory=list)


class KnowledgeFileUploadRequest(BaseModel):
    collection_id: str = Field(min_length=2, max_length=80, pattern=r"^[a-zA-Z0-9_\-]+$")
    filename: str = Field(min_length=1, max_length=200)
    content_base64: str


class KnowledgeFileInfo(BaseModel):
    collection_id: str
    filename: str
    size_bytes: int
    uploaded_at: str


class ScriptFileUploadRequest(BaseModel):
    collection_id: str = Field(min_length=2, max_length=80, pattern=r"^[a-zA-Z0-9_\-]+$")
    filename: str = Field(min_length=1, max_length=200)
    content_base64: str


class ScriptFileInfo(BaseModel):
    collection_id: str
    filename: str
    size_bytes: int
    uploaded_at: str
    executable: bool = False
    runtime_note: str = "Stored only. Execution requires a local/sandbox runner."


class ScriptExecuteRequest(BaseModel):
    collection_id: str = Field(min_length=2, max_length=80, pattern=r"^[a-zA-Z0-9_\-]+$")
    filename: str = Field(min_length=1, max_length=200)
    payload: dict[str, Any] = Field(default_factory=dict)
    trusted_local_execution: bool = False


class ScriptExecuteResponse(BaseModel):
    status: Literal["success", "blocked", "failed"]
    output: dict[str, Any] | None = None
    stdout: str = ""
    stderr: str = ""
    message: str = ""


class ArtifactFileUploadRequest(BaseModel):
    collection_id: str = Field(min_length=2, max_length=80, pattern=r"^[a-zA-Z0-9_\-]+$")
    filename: str = Field(min_length=1, max_length=200)
    content_base64: str
    artifact_type: Literal["text", "json", "pdf", "docx", "markdown", "csv", "binary"] = "binary"


class ArtifactFileInfo(BaseModel):
    collection_id: str
    filename: str
    artifact_type: str
    size_bytes: int
    uploaded_at: str


class PackageTemplateSummary(BaseModel):
    id: str
    name: str
    description: str = ""
    domain: str = ""


class PackageSummary(BaseModel):
    id: str
    name: str
    version: str
    description: str
    kind: Literal["core", "domain"] = "domain"
    enabled: bool = True
    built_in: bool = True
    block_types: list[str] = Field(default_factory=list)
    templates: list[PackageTemplateSummary] = Field(default_factory=list)
    required_credentials: list[str] = Field(default_factory=list)
    capabilities: list[str] = Field(default_factory=list)


class PackageActionResult(BaseModel):
    package_id: str
    status: str  # "installed" | "uninstalled"
    path: str | None = None
    message: str | None = None
