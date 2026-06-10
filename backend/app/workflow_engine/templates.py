from __future__ import annotations

import json
from pathlib import Path

from app.config import get_settings
from app.packages.registry import find_package_template, list_packages
from app.workflow_engine.models import WorkflowDefinition


def templates_root() -> Path:
    return get_settings().templates_dir


def list_templates() -> list[dict[str, str]]:
    templates: list[dict[str, str]] = []
    seen: set[str] = set()
    for package in list_packages():
        if not package.enabled:
            continue
        for template in package.templates:
            templates.append({"id": template.id, "name": template.name, "domain": template.domain, "description": template.description, "package_id": package.id})
            seen.add(template.id)
    root = templates_root()
    if root.exists():
        for workflow_file in root.glob("*/workflow.json"):
            workflow = WorkflowDefinition.model_validate_json(workflow_file.read_text(encoding="utf-8"))
            if workflow.manifest.id in seen:
                continue
            templates.append({"id": workflow.manifest.id, "name": workflow.manifest.name, "domain": workflow.manifest.domain, "description": workflow.manifest.description, "package_id": "legacy"})
    return templates


def load_template(template_id: str) -> WorkflowDefinition:
    package_path = find_package_template(template_id)
    path = package_path or (templates_root() / template_id / "workflow.json")
    if not path.exists():
        raise FileNotFoundError(f"Template not found: {template_id}")
    return WorkflowDefinition.model_validate_json(path.read_text(encoding="utf-8"))


def resolve_template_resource(template_id: str, relative_path: str) -> str | None:
    """Return the text of a template-relative resource (prompt / schema), or ``None``.

    Resources live alongside the template's ``workflow.json`` (e.g. ``prompts/...``,
    ``schemas/...``). A path-traversal guard keeps reads inside the template directory so a
    crafted workflow JSON cannot read arbitrary files.
    """
    if not relative_path:
        return None
    package_path = find_package_template(template_id)
    base = package_path.parent if package_path else (templates_root() / template_id)
    try:
        base_resolved = base.resolve()
        candidate = (base / relative_path).resolve()
    except OSError:
        return None
    if candidate != base_resolved and base_resolved not in candidate.parents:
        return None  # escaped the template directory
    if not candidate.is_file():
        return None
    try:
        return candidate.read_text(encoding="utf-8")
    except OSError:
        return None


def save_user_workflow(workflow: WorkflowDefinition) -> Path:
    root = get_settings().workflow_projects_dir / workflow.manifest.id
    root.mkdir(parents=True, exist_ok=True)
    path = root / "workflow.json"
    path.write_text(json.dumps(workflow.model_dump(mode="json"), indent=2, ensure_ascii=False), encoding="utf-8")
    return path
