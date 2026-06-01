from __future__ import annotations

import base64
from datetime import UTC, datetime
from pathlib import Path
import json
import re
import subprocess
import sys
import tempfile

from app.config import get_settings
from app.schemas import ScriptExecuteRequest, ScriptExecuteResponse, ScriptFileInfo, ScriptFileUploadRequest

_ALLOWED_SUFFIXES = {'.py'}


class ScriptLibrary:
    """Stores scripts and provides explicit trusted-local test execution.

    Uploaded Python is never run automatically from a workflow. A local user can
    explicitly run a script test through the narrow process(payload)->dict
    protocol; hosted execution still requires a hardened sandbox.
    """

    def __init__(self) -> None:
        self.root = get_settings().project_root / 'data' / 'script_uploads'
        self.root.mkdir(parents=True, exist_ok=True)

    def _collection(self, collection_id: str) -> Path:
        if not re.fullmatch(r'[a-zA-Z0-9_\-]{2,80}', collection_id):
            raise ValueError('Invalid collection identifier.')
        path = self.root / collection_id
        path.mkdir(parents=True, exist_ok=True)
        return path

    def _safe_name(self, filename: str) -> str:
        name = Path(filename).name
        name = re.sub(r'[^a-zA-Z0-9가-힣._() \-]', '_', name)
        if Path(name).suffix.lower() not in _ALLOWED_SUFFIXES:
            raise ValueError('Only .py script files are accepted.')
        return name

    def save(self, request: ScriptFileUploadRequest) -> ScriptFileInfo:
        filename = self._safe_name(request.filename)
        try:
            content = base64.b64decode(request.content_base64, validate=True)
        except Exception as exc:
            raise ValueError('Invalid file upload encoding.') from exc
        if len(content) > 2 * 1024 * 1024:
            raise ValueError('Script file exceeds 2 MB prototype limit.')
        path = self._collection(request.collection_id) / filename
        path.write_bytes(content)
        return self._info(request.collection_id, path)

    def _info(self, collection_id: str, path: Path) -> ScriptFileInfo:
        stat = path.stat()
        return ScriptFileInfo(
            collection_id=collection_id,
            filename=path.name,
            size_bytes=stat.st_size,
            uploaded_at=datetime.fromtimestamp(stat.st_mtime, UTC).isoformat(),
        )

    def list(self, collection_id: str) -> list[ScriptFileInfo]:
        path = self._collection(collection_id)
        return [self._info(collection_id, item) for item in sorted(path.iterdir()) if item.is_file()]

    def execute(self, request: ScriptExecuteRequest) -> ScriptExecuteResponse:
        """Execute a trusted local script through a narrow JSON process(payload) protocol.

        This is intentionally opt-in. It is suitable for the owner running local scripts
        on their own machine, not for hosted multi-tenant execution.
        """
        if not request.trusted_local_execution:
            return ScriptExecuteResponse(
                status="blocked",
                message="Enable trusted local execution explicitly before running a custom script.",
            )
        filename = self._safe_name(request.filename)
        script_path = self._collection(request.collection_id) / filename
        if not script_path.exists():
            return ScriptExecuteResponse(status="failed", message="Uploaded script was not found.")
        wrapper = r"""
import importlib.util, json, sys
script_path = sys.argv[1]
payload_path = sys.argv[2]
spec = importlib.util.spec_from_file_location('decisioncanvas_user_script', script_path)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
if not hasattr(module, 'process') or not callable(module.process):
    raise RuntimeError('Custom script must define process(payload: dict) -> dict.')
with open(payload_path, 'r', encoding='utf-8') as file:
    payload = json.load(file)
result = module.process(payload)
if not isinstance(result, dict):
    raise RuntimeError('process(payload) must return a JSON object/dict.')
print('__DECISIONCANVAS_RESULT__' + json.dumps(result, ensure_ascii=False))
"""
        try:
            with tempfile.TemporaryDirectory(prefix="decisioncanvas_") as temp_dir:
                payload_path = Path(temp_dir) / "payload.json"
                payload_path.write_text(json.dumps(request.payload, ensure_ascii=False), encoding="utf-8")
                completed = subprocess.run(
                    [sys.executable, "-I", "-c", wrapper, str(script_path), str(payload_path)],
                    capture_output=True, text=True, timeout=5, cwd=str(self.root),
                )
        except subprocess.TimeoutExpired:
            return ScriptExecuteResponse(status="failed", message="Script execution timed out after 5 seconds.")
        stdout = completed.stdout[-8000:]
        stderr = completed.stderr[-8000:]
        marker = '__DECISIONCANVAS_RESULT__'
        if completed.returncode != 0:
            return ScriptExecuteResponse(status="failed", stdout=stdout, stderr=stderr, message="Script execution failed.")
        result_line = next((line[len(marker):] for line in stdout.splitlines() if line.startswith(marker)), None)
        if result_line is None:
            return ScriptExecuteResponse(status="failed", stdout=stdout, stderr=stderr, message="Script returned no protocol output.")
        try:
            result = json.loads(result_line)
        except json.JSONDecodeError:
            return ScriptExecuteResponse(status="failed", stdout=stdout, stderr=stderr, message="Script output is not valid JSON.")
        return ScriptExecuteResponse(status="success", output=result, stdout=stdout, stderr=stderr, message="Trusted local script completed.")
