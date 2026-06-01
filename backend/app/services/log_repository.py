from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.config import get_settings


class JsonlLogRepository:
    def __init__(self, log_dir: Path | None = None) -> None:
        self.log_dir = log_dir or (get_settings().data_dir / "logs")
        self.log_dir.mkdir(parents=True, exist_ok=True)

    def append(self, log_name: str, payload: dict[str, Any]) -> None:
        record = {
            "logged_at_utc": datetime.now(timezone.utc).isoformat(),
            **payload,
        }
        with (self.log_dir / f"{log_name}.jsonl").open("a", encoding="utf-8") as file:
            file.write(json.dumps(record, ensure_ascii=False) + "\n")
