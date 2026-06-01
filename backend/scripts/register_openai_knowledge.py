"""One-time OpenAI Vector Store registration for static knowledge documents.

Run from project root after adding OPENAI_API_KEY to .env:
    python backend/scripts/register_openai_knowledge.py
Then copy the printed OPENAI_VECTOR_STORE_ID into .env.
"""
from __future__ import annotations

import sys
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from openai import OpenAI  # noqa: E402
from app.config import get_settings  # noqa: E402


KNOWLEDGE_FILES = [
    "knowledge/canonical/operational_spec.md",
    "knowledge/canonical/gpt_runtime_bridge.md",
    "knowledge/theory/ict_theory_figure_captions.md",
    "knowledge/theory/ict_theory_ai_optimized_english.pdf",
]


def main() -> None:
    settings = get_settings()
    if not settings.openai_api_key:
        raise SystemExit("OPENAI_API_KEY is missing. Copy .env.example to .env and add your key first.")

    paths = [settings.resources_dir / relative for relative in KNOWLEDGE_FILES]
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise SystemExit(f"Missing knowledge files: {missing}")

    client = OpenAI(api_key=settings.openai_api_key)
    vector_store = client.vector_stores.create(name="ICT Trading Static Knowledge")
    with ExitStack() as stack:
        streams = [stack.enter_context(path.open("rb")) for path in paths]
        batch = client.vector_stores.file_batches.upload_and_poll(
            vector_store_id=vector_store.id,
            files=streams,
        )

    print(f"Upload status: {batch.status}")
    print(f"OPENAI_VECTOR_STORE_ID={vector_store.id}")
    print("Paste this value into the project-root .env file.")


if __name__ == "__main__":
    main()
