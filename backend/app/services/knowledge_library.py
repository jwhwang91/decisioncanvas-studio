from __future__ import annotations

import base64
from datetime import UTC, datetime
from pathlib import Path
import re

from app.config import get_settings
from app.schemas import KnowledgeFileInfo, KnowledgeFileUploadRequest

_ALLOWED_SUFFIXES = {".md", ".txt", ".pdf", ".json", ".yaml", ".yml"}
# Suffixes whose text can be read directly. PDFs are uploadable but need the Document
# Parser milestone before their text is extractable, so they are reported as unavailable.
_TEXT_SUFFIXES = {".md", ".txt", ".json", ".yaml", ".yml"}
# Defensive cap so an oversized collection can never blow up an agent's prompt/context.
_MAX_KNOWLEDGE_CHARS = 200_000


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

    def read(self, collection_id: str, *, max_chars: int = _MAX_KNOWLEDGE_CHARS) -> dict:
        """Concatenate the readable text files of a collection into one knowledge payload.

        Returns a dict usable directly as a ``KnowledgeContext`` payload:
        ``knowledge_text`` (the concatenated content, each file prefixed with its name),
        ``sources`` (files included), ``unavailable`` (PDFs / unreadable files skipped),
        and ``char_count``. Truncates at ``max_chars`` and records a marker if it does.
        """
        path = self._collection(collection_id)
        chunks: list[str] = []
        sources: list[str] = []
        unavailable: list[str] = []
        total = 0
        truncated = False
        for item in sorted(path.iterdir()):
            if not item.is_file():
                continue
            suffix = item.suffix.lower()
            if suffix not in _TEXT_SUFFIXES:
                unavailable.append(item.name)  # e.g. .pdf — needs the Document Parser
                continue
            try:
                text = item.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError):
                unavailable.append(item.name)
                continue
            remaining = max_chars - total
            if remaining <= 0:
                truncated = True
                break
            if len(text) > remaining:
                text = text[:remaining]
                truncated = True
            chunks.append(f"## {item.name}\n{text}")
            sources.append(item.name)
            total += len(text)
        knowledge_text = "\n\n".join(chunks)
        if truncated:
            knowledge_text += "\n\n[knowledge truncated at prototype size limit]"
        return {
            "knowledge_text": knowledge_text,
            "sources": sources,
            "unavailable": unavailable,
            "char_count": total,
        }
