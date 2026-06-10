from __future__ import annotations

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse

from app.config import get_settings
from app.providers.registry import provider_catalog
from app.schemas import (
    ArtifactFileInfo,
    ArtifactFileUploadRequest,
    CredentialSummary,
    CredentialUpsertRequest,
    KnowledgeFileInfo,
    KnowledgeFileUploadRequest,
    PackageActionResult,
    PackageSummary,
    ResourceStatus,
    ScriptExecuteRequest,
    ScriptExecuteResponse,
    ScriptFileInfo,
    ScriptFileUploadRequest,
)
from app.services.credential_store import CredentialStore
from app.services.knowledge_library import KnowledgeLibrary
from app.services.script_library import ScriptLibrary
from app.services.artifact_library import ArtifactLibrary
from app.services.resource_status import get_resource_status
from app.packages.registry import get_package, get_package_blocks, install_package, list_available_packages, list_packages, uninstall_package
from app.storage import init_db, upsert_workflow_project
from app.workflow_engine.compiler import validate_workflow
from app.workflow_engine.models import WorkflowDefinition, WorkflowSaveResponse, WorkflowValidationResponse
from app.workflow_engine.runtime import WorkflowRunRequest, run_workflow
from app.workflow_engine.templates import list_templates, load_template, save_user_workflow

settings = get_settings()
app = FastAPI(title="DecisionCanvas Studio API", version="0.4.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def startup() -> None:
    init_db()


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "product": "DecisionCanvas Studio",
        "demo_mode": settings.demo_mode,
        "agent_mode": settings.agent_mode,
        "api_configured": {
            "openai": bool(settings.openai_api_key),
            "gemini": bool(settings.gemini_api_key),
            "anthropic": bool(settings.anthropic_api_key),
            "ollama": bool(settings.ollama_base_url),
        },
    }


@app.get("/api/resources/status", response_model=ResourceStatus)
def resources_status() -> ResourceStatus:
    return get_resource_status()


@app.get("/api/credentials", response_model=list[CredentialSummary])
def credentials_status() -> list[CredentialSummary]:
    """List credential aliases and configuration status without returning secret values."""
    return CredentialStore().list_summaries()


@app.post("/api/credentials", response_model=CredentialSummary)
def configure_credential(request: CredentialUpsertRequest) -> CredentialSummary:
    """Store a local-only credential reference for Agent or Data Source blocks."""
    return CredentialStore().upsert(request.alias, request.provider, request.values)


@app.get("/api/knowledge/{collection_id}", response_model=list[KnowledgeFileInfo])
def list_knowledge_files(collection_id: str) -> list[KnowledgeFileInfo]:
    try:
        return KnowledgeLibrary().list(collection_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/knowledge/upload", response_model=KnowledgeFileInfo)
def upload_knowledge_file(request: KnowledgeFileUploadRequest) -> KnowledgeFileInfo:
    try:
        return KnowledgeLibrary().save(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/artifacts/{collection_id}", response_model=list[ArtifactFileInfo])
def list_input_artifacts(collection_id: str) -> list[ArtifactFileInfo]:
    try:
        return ArtifactLibrary().list(collection_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/artifacts/upload", response_model=ArtifactFileInfo)
def upload_input_artifact(request: ArtifactFileUploadRequest) -> ArtifactFileInfo:
    try:
        return ArtifactLibrary().save(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.get("/api/scripts/{collection_id}", response_model=list[ScriptFileInfo])
def list_script_files(collection_id: str) -> list[ScriptFileInfo]:
    try:
        return ScriptLibrary().list(collection_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/scripts/upload", response_model=ScriptFileInfo)
def upload_script_file(request: ScriptFileUploadRequest) -> ScriptFileInfo:
    try:
        return ScriptLibrary().save(request)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/scripts/execute", response_model=ScriptExecuteResponse)
def execute_local_script(request: ScriptExecuteRequest) -> ScriptExecuteResponse:
    return ScriptLibrary().execute(request)


@app.get("/api/packages", response_model=list[PackageSummary])
def packages() -> list[PackageSummary]:
    return list_packages()


@app.get("/api/packages/available", tags=["packages"])
def get_available_packages_route():
    settings = get_settings()
    return list_available_packages(
        private_packages_dir=settings.private_packages_dir,
        installed_packages_dir=settings.packages_dir,
    )


@app.get("/api/blocks", tags=["packages"])
def get_all_blocks():
    return get_package_blocks()


@app.get("/api/packages/{package_id}", response_model=PackageSummary)
def package_detail(package_id: str) -> PackageSummary:
    try:
        return get_package(package_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/packages/{package_id}/install", response_model=PackageActionResult, tags=["packages"])
def install_package_route(package_id: str):
    settings = get_settings()
    try:
        result = install_package(
            package_id=package_id,
            private_packages_dir=settings.private_packages_dir,
            installed_packages_dir=settings.packages_dir,
        )
        return PackageActionResult(**result)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except FileExistsError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.delete("/api/packages/{package_id}", response_model=PackageActionResult, tags=["packages"])
def uninstall_package_route(package_id: str):
    settings = get_settings()
    try:
        result = uninstall_package(
            package_id=package_id,
            installed_packages_dir=settings.packages_dir,
        )
        return PackageActionResult(**result)
    except FileNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/api/providers")
def providers() -> list[dict]:
    """Expose selectable providers for Agent Block configuration."""
    return provider_catalog()


@app.get("/api/workflows/templates")
def workflow_templates() -> list[dict[str, str]]:
    return list_templates()


@app.get("/api/workflows/templates/{template_id}", response_model=WorkflowDefinition)
def workflow_template(template_id: str) -> WorkflowDefinition:
    try:
        return load_template(template_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/workflows/validate", response_model=WorkflowValidationResponse)
def validate_canvas_workflow(workflow: WorkflowDefinition) -> WorkflowValidationResponse:
    return validate_workflow(workflow)


@app.post("/api/workflows/run")
async def run_canvas_workflow(request: WorkflowRunRequest) -> StreamingResponse:
    """Execute a workflow graph and stream runtime events as newline-delimited JSON.

    Each line is a RuntimeEvent. Agent calls run in mock mode while agent_mode=mock;
    live order submission stays blocked unless the full server-side gate chain is met.
    """
    async def event_stream():
        async for event in run_workflow(request):
            yield event.model_dump_json() + "\n"

    return StreamingResponse(
        event_stream(),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/workflows/save", response_model=WorkflowSaveResponse)
def save_canvas_workflow(workflow: WorkflowDefinition) -> WorkflowSaveResponse:
    validation = validate_workflow(workflow)
    if not validation.valid:
        raise HTTPException(status_code=422, detail=validation.model_dump(mode="json"))
    path = save_user_workflow(workflow)
    upsert_workflow_project(workflow.manifest.id, workflow.manifest.domain, workflow.model_dump(mode="json"))
    return WorkflowSaveResponse(
        workflow_id=workflow.manifest.id,
        saved_path=str(path.relative_to(settings.project_root)),
        validation=validation,
    )
