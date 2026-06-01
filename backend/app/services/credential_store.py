from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from app.config import get_settings
from app.schemas import CredentialSummary


DEFAULT_CREDENTIALS: list[tuple[str, str]] = [
    ("OPENAI_DEFAULT", "openai"),
    ("GEMINI_DEFAULT", "gemini"),
    ("ANTHROPIC_DEFAULT", "anthropic"),
    ("BINANCE_READ_ONLY", "binance"),
    ("OLLAMA_LOCAL", "ollama"),
]


class CredentialStore:
    """Local-only credential vault abstraction.

    This prototype stores secrets in a git-ignored local JSON file. The API never
    returns secret values. A hosted deployment must replace this with an encrypted
    secret manager.
    """

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or get_settings().credential_store_path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def _read(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}

    def _write(self, data: dict[str, Any]) -> None:
        self.path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        try:
            os.chmod(self.path, 0o600)
        except OSError:
            pass

    def upsert(self, alias: str, provider: str, values: dict[str, str]) -> CredentialSummary:
        cleaned = {key: value.strip() for key, value in values.items() if value and value.strip()}
        data = self._read()
        data[alias] = {"provider": provider, "values": cleaned}
        self._write(data)
        return self.summary(alias, provider)

    def values(self, alias: str) -> dict[str, str]:
        entry = self._read().get(alias, {})
        return dict(entry.get("values", {}))

    def summary(self, alias: str, provider: str | None = None) -> CredentialSummary:
        entry = self._read().get(alias, {})
        stored_values = entry.get("values", {})
        actual_provider = str(entry.get("provider") or provider or "unknown")
        return CredentialSummary(
            alias=alias,
            provider=actual_provider,
            configured=bool(stored_values),
            configured_fields=sorted(stored_values.keys()),
        )

    def list_summaries(self) -> list[CredentialSummary]:
        data = self._read()
        known = {alias: provider for alias, provider in DEFAULT_CREDENTIALS}
        for alias, entry in data.items():
            known.setdefault(alias, str(entry.get("provider", "unknown")))
        return [self.summary(alias, provider) for alias, provider in known.items()]
