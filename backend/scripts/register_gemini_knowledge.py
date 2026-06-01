"""One-time Gemini File Search Store registration for static knowledge documents.

Run from project root after adding GEMINI_API_KEY to .env:
    python backend/scripts/register_gemini_knowledge.py
Then copy the printed GEMINI_FILE_SEARCH_STORE_NAME into .env.
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from google import genai  # noqa: E402
from app.config import get_settings  # noqa: E402


KNOWLEDGE_FILES = [
    "knowledge/canonical/operational_spec.md",
    "knowledge/canonical/gpt_runtime_bridge.md",
    "knowledge/theory/ict_theory_figure_captions.md",
    "knowledge/theory/ict_theory_ai_optimized_english.pdf",
]


def main() -> None:
    settings = get_settings()
    if not settings.gemini_api_key:
        raise SystemExit("GEMINI_API_KEY is missing. Copy .env.example to .env and add your key first.")

    paths = [settings.resources_dir / relative for relative in KNOWLEDGE_FILES]
    missing = [str(path) for path in paths if not path.exists()]
    if missing:
        raise SystemExit(f"Missing knowledge files: {missing}")

    client = genai.Client(api_key=settings.gemini_api_key)
    store = client.file_search_stores.create(
        config={
            "display_name": "ICT Trading Static Knowledge",
            "embedding_model": "models/gemini-embedding-2",
        }
    )
    for path in paths:
        print(f"Indexing: {path.name}")
        operation = client.file_search_stores.upload_to_file_search_store(
            file=str(path),
            file_search_store_name=store.name,
            config={"display_name": path.name},
        )
        while not operation.done:
            time.sleep(5)
            operation = client.operations.get(operation)

    print(f"GEMINI_FILE_SEARCH_STORE_NAME={store.name}")
    print("Paste this value into the project-root .env file.")


if __name__ == "__main__":
    main()
