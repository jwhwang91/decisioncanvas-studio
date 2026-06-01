from __future__ import annotations

import json
import sqlite3
from typing import Any

from app.config import get_settings


def get_conn() -> sqlite3.Connection:
    db_path = get_settings().db_path
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS workflow_projects (
                workflow_id TEXT PRIMARY KEY,
                updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                domain TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )
            """
        )
        conn.commit()


def upsert_workflow_project(workflow_id: str, domain: str, payload: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO workflow_projects(workflow_id, domain, payload_json)
            VALUES (?, ?, ?)
            ON CONFLICT(workflow_id) DO UPDATE SET
                domain = excluded.domain,
                payload_json = excluded.payload_json,
                updated_at = CURRENT_TIMESTAMP
            """,
            (workflow_id, domain, json.dumps(payload, ensure_ascii=False)),
        )
        conn.commit()


def get_workflow_project(workflow_id: str) -> dict[str, Any] | None:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT payload_json FROM workflow_projects WHERE workflow_id = ?", (workflow_id,)
        ).fetchone()
    return json.loads(row["payload_json"]) if row else None
