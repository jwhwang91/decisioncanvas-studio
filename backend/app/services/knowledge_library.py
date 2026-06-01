from __future__ import annotations

import base64
from datetime import UTC, datetime
from pathlib import Path
import re

from app.config import get_settings
from app.schemas import KnowledgeFileInfo, KnowledgeFileUploadRequest

_ALLOWED_SUFFIXES = {".md", ".txt", ".pdf", ".json", ".yaml", ".yml"}


class KnowledgeLibrary:
    """Manages local knowledge resources selected by Knowledge Base blocks.

    Files are stored locally now. A later retrieval-index block can index this
    collection for OpenAI/Gemini/local RAG providers without changing the graph.
    """

    def __init__(self) -> None:
        self.root = get_settings().knowledge_uploads_dir
        self.root.mkdir(parents=True, exist_ok=True)

    def _collection(self, collection_id: str) -> Path:
        if not re.fullmatch(r"[a-zA-Z0-9_\-]{2,80}", collection_id):
            raise ValueError("Invalid collection identifier.")
        path = self.root / collection_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _safe_name(self, filename: str) -> str:
        name = Path(filename).name
        name = re.sub(r"[^a-zA-Z0-9가-힣._() -]", "_", name)
        if Path(name).suffix.lower() not in _ALLOWED_SUFFIXES:
            raise ValueError("Allowed knowledge files: .md, .txt, .pdf, .json, .yaml, .yml")
        return name

    def save(self, request: KnowledgeFileUploadRequest) -> KnowledgeFileInfo:
        filename = self._safe_name(request.filename)
        try:
            content = base64.b64decode(request.content_base64, validate=True)
        except Exception as exc:
            raise ValueError("Invalid file upload encoding.") from exc
        if len(content) > 25 * 1024 * 1024:
            raise ValueError("Knowledge file exceeds 25 MB prototype limit.")
        path = self._collection(request.collection_id) / filename
        path.write_bytes(content)
        return self._info(request.collection_id, path)

    def _info(self, collection_id: str, path: Path) -> KnowledgeFileInfo:
        stat = path.stat()
        return KnowledgeFileInfo(
            collection_id=collection_id,
            filename=path.name,
            size_bytes=stat.st_size,
            uploaded_at=datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
        )

    def list(self, collection_id: str) -> list[KnowledgeFileInfo]:
        path = self._collection(collection_id)
        return [self._info(collection_id, item) for item in sorted(path.iterdir()) if item.is_file()]
