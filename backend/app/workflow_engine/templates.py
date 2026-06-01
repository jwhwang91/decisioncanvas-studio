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


def save_user_workflow(workflow: WorkflowDefinition) -> Path:
    root = get_settings().workflow_projects_dir / workflow.manifest.id
    root.mkdir(parents=True, exist_ok=True)
    path = root / "workflow.json"
    path.write_text(json.dumps(workflow.model_dump(mode="json"), indent=2, ensure_ascii=False), encoding="utf-8")
    return path
