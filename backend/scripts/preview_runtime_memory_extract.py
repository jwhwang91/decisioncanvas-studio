"""Preview the compact RuntimeMemory payload sent for a setup review."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.schemas import SetupInput  # noqa: E402
from app.services.runtime_memory_service import RuntimeMemoryService  # noqa: E402


def main() -> None:
    example = ROOT / "backend" / "examples" / "setup_GRASSUSDT_short.json"
    setup = SetupInput.model_validate_json(example.read_text(encoding="utf-8"))
    extract = RuntimeMemoryService().extract_for_setup(setup)
    print(json.dumps(extract, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
