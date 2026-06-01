from __future__ import annotations

from pathlib import Path
import re as _re
import shutil
import yaml

from app.config import get_settings
from app.schemas import PackageSummary, PackageTemplateSummary


def packages_root() -> Path:
    return get_settings().packages_dir


def _read_manifest(path: Path) -> dict:
    try:
        return yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception as exc:
        raise ValueError(f"Invalid package manifest: {path.name}: {exc}") from exc


def _manifest_files() -> list[Path]:
    root = packages_root()
    if not root.exists():
        return []
    return sorted(root.glob("*/package.yaml"))


def list_packages() -> list[PackageSummary]:
    output: list[PackageSummary] = []
    for manifest_file in _manifest_files():
        raw = _read_manifest(manifest_file)
        output.append(PackageSummary(
            id=str(raw["id"]), name=str(raw.get("name", raw["id"])), version=str(raw.get("version", "0.1.0")),
            description=str(raw.get("description", "")), kind=str(raw.get("kind", "domain")), enabled=bool(raw.get("enabled", True)),
            built_in=bool(raw.get("built_in", True)), block_types=[str(item) for item in raw.get("block_types", [])],
            templates=[PackageTemplateSummary(**item) for item in raw.get("templates", [])],
            required_credentials=[str(item) for item in raw.get("required_credentials", [])],
            capabilities=[str(item) for item in raw.get("capabilities", [])],
        ))
    return output


def get_package(package_id: str) -> PackageSummary:
    for package in list_packages():
        if package.id == package_id:
            return package
    raise FileNotFoundError(f"Package not found: {package_id}")


def find_package_template(template_id: str) -> Path | None:
    for manifest_file in _manifest_files():
        raw = _read_manifest(manifest_file)
        if not raw.get("enabled", True):
            continue
        for item in raw.get("templates", []):
            if str(item.get("id")) == template_id:
                candidate = manifest_file.parent / str(item.get("path", f"templates/{template_id}/workflow.json"))
                if candidate.exists():
                    return candidate
    return None


def get_package_blocks(packages_dir: str | None = None) -> list[dict]:
    """Return all block definitions from installed packages that have a blocks/catalog.json."""
    root = Path(packages_dir) if packages_dir else packages_root()
    blocks: list[dict] = []
    for catalog_path in sorted(root.glob("*/blocks/catalog.json")):
        try:
            import json
            raw = json.loads(catalog_path.read_text(encoding="utf-8"))
            pkg_id = raw.get("package_id", catalog_path.parent.parent.name)
            pkg_label = raw.get("package_label", pkg_id)
            for block in raw.get("blocks", []):
                blocks.append({**block, "packageId": pkg_id, "packageLabel": pkg_label})
        except Exception:
            continue
    return blocks


def list_available_packages(private_packages_dir: str, installed_packages_dir: str) -> list[dict]:
    """Return packages present in private_packages_dir but not yet installed."""
    private_root = Path(private_packages_dir)
    if not private_root.exists():
        return []
    installed_ids = {p.id for p in list_packages()}
    available = []
    for manifest_path in sorted(private_root.glob("*/package.yaml")):
        try:
            with open(manifest_path, "r", encoding="utf-8") as f:
                meta = yaml.safe_load(f)
            pkg_id = manifest_path.parent.name
            if pkg_id not in installed_ids:
                available.append({
                    "id": pkg_id,
                    "name": meta.get("name", pkg_id),
                    "version": meta.get("version", "0.1.0"),
                    "description": meta.get("description", ""),
                    "kind": meta.get("kind", "domain"),
                    "enabled": False,
                    "built_in": False,
                    "block_types": [b.get("id", "") for b in meta.get("blocks", [])],
                    "templates": [{"id": t.get("id", ""), "name": t.get("name", ""), "description": t.get("description", ""), "domain": t.get("domain", "")} for t in meta.get("templates", [])],
                    "required_credentials": meta.get("required_credentials", []),
                    "capabilities": meta.get("capabilities", []),
                })
        except Exception:
            continue
    return available


def install_package(package_id: str, private_packages_dir: str, installed_packages_dir: str) -> dict:
    """Copy a package from private_packages_dir into installed_packages_dir."""
    if not _re.match(r"^[a-zA-Z0-9_-]+$", package_id):
        raise ValueError(f"Invalid package_id: {package_id!r}")
    src = Path(private_packages_dir) / package_id
    dst = Path(installed_packages_dir) / package_id
    if not src.exists():
        raise FileNotFoundError(f"Package {package_id!r} not found in {private_packages_dir}")
    if dst.exists():
        raise FileExistsError(f"Package {package_id!r} is already installed")
    shutil.copytree(str(src), str(dst))
    return {"package_id": package_id, "status": "installed", "path": str(dst)}


def uninstall_package(package_id: str, installed_packages_dir: str) -> dict:
    """Remove a package from installed_packages_dir. Refuses to remove core_blocks."""
    if not _re.match(r"^[a-zA-Z0-9_-]+$", package_id):
        raise ValueError(f"Invalid package_id: {package_id!r}")
    if package_id == "core_blocks":
        raise ValueError("core_blocks is built-in and cannot be uninstalled")
    dst = Path(installed_packages_dir) / package_id
    if not dst.exists():
        raise FileNotFoundError(f"Package {package_id!r} is not installed")
    shutil.rmtree(str(dst))
    return {"package_id": package_id, "status": "uninstalled"}
