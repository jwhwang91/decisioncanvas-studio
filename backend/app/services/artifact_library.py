from __future__ import annotations

import base64
from datetime import UTC, datetime
from pathlib import Path
import re

from app.config import get_settings
from app.schemas import ArtifactFileInfo, ArtifactFileUploadRequest

_ALLOWED_SUFFIXES = {".txt", ".md", ".json", ".csv", ".pdf", ".docx"}
_SUFFIX_TYPES = {".txt": "text", ".md": "markdown", ".json": "json", ".csv": "csv", ".pdf": "pdf", ".docx": "docx"}


class ArtifactLibrary:
    """Stores generic user-provided input artifacts locally without embedding them in workflow JSON."""

    def __init__(self) -> None:
        self.root = get_settings().artifact_uploads_dir
        self.root.mkdir(parents=True, exist_ok=True)

    def _collection(self, collection_id: str) -> Path:
        if not re.fullmatch(r"[a-zA-Z0-9_\-]{2,80}", collection_id):
            raise ValueError("Invalid artifact collection identifier.")
        path = self.root / collection_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _safe_name(self, filename: str) -> str:
        name = re.sub(r"[^a-zA-Z0-9가-힣._() -]", "_", Path(filename).name)
        if Path(name).suffix.lower() not in _ALLOWED_SUFFIXES:
            raise ValueError("Allowed input artifacts: .txt, .md, .json, .csv, .pdf, .docx")
        return name

    def save(self, request: ArtifactFileUploadRequest) -> ArtifactFileInfo:
        filename = self._safe_name(request.filename)
        try:
            content = base64.b64decode(request.content_base64, validate=True)
        except Exception as exc:
            raise ValueError("Invalid file upload encoding.") from exc
        if len(content) > 25 * 1024 * 1024:
            raise ValueError("Input artifact exceeds 25 MB prototype limit.")
        path = self._collection(request.collection_id) / filename
        path.write_bytes(content)
        return self._info(request.collection_id, path)

    def _info(self, collection_id: str, path: Path) -> ArtifactFileInfo:
        stat = path.stat()
        suffix = path.suffix.lower()
        return ArtifactFileInfo(collection_id=collection_id, filename=path.name, artifact_type=_SUFFIX_TYPES.get(suffix, "binary"), size_bytes=stat.st_size, uploaded_at=datetime.fromtimestamp(stat.st_mtime, UTC).isoformat())

    def list(self, collection_id: str) -> list[ArtifactFileInfo]:
        return [self._info(collection_id, item) for item in sorted(self._collection(collection_id).iterdir()) if item.is_file()]
