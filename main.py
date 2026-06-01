"""
One-command launcher for DecisionCanvas Studio.

Run from the project root:
    python main.py

What it does:
1. Installs backend dependencies if they are missing.
2. Runs FastAPI backend on http://localhost:8000.
3. Repairs non-portable npm lock files created from private build registries.
4. Installs or refreshes frontend dependencies when required packages are missing.
5. Runs Next.js frontend on http://localhost:3000.
6. Opens the browser automatically.

Environment overrides:
    BACKEND_PORT=8000
    FRONTEND_PORT=3000
    SKIP_INSTALL=1
    NO_BROWSER=1
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path
from typing import Iterable

PROJECT_ROOT = Path(__file__).resolve().parent
BACKEND_DIR = PROJECT_ROOT / "backend"
FRONTEND_DIR = PROJECT_ROOT / "frontend"
BACKEND_PORT = int(os.getenv("BACKEND_PORT", "8000"))
FRONTEND_PORT = int(os.getenv("FRONTEND_PORT", "3000"))
SKIP_INSTALL = os.getenv("SKIP_INSTALL", "0") == "1"
NO_BROWSER = os.getenv("NO_BROWSER", "0") == "1"


def banner(message: str) -> None:
    print("\n" + "=" * 78)
    print(message)
    print("=" * 78)


def fail(message: str, exit_code: int = 1) -> None:
    print(f"\n[ERROR] {message}")
    raise SystemExit(exit_code)


def run_blocking(cmd: list[str], cwd: Path, label: str) -> None:
    print(f"\n[{label}] cwd={cwd}")
    print(f"[{label}] $ {' '.join(cmd)}")
    result = subprocess.run(cmd, cwd=str(cwd))
    if result.returncode != 0:
        fail(f"{label} failed with exit code {result.returncode}", result.returncode)


def popen(cmd: list[str], cwd: Path, label: str) -> subprocess.Popen:
    print(f"\n[{label}] cwd={cwd}")
    print(f"[{label}] $ {' '.join(cmd)}")
    # Inherit stdout/stderr so logs appear in this terminal.
    return subprocess.Popen(cmd, cwd=str(cwd))


def command_exists(name: str) -> str | None:
    if os.name == "nt" and not name.endswith(".cmd"):
        found = shutil.which(name + ".cmd")
        if found:
            return found
    return shutil.which(name)


def ensure_project_layout() -> None:
    if not BACKEND_DIR.exists() or not FRONTEND_DIR.exists():
        fail(
            "main.py must be placed in the project root that contains both "
            "backend/ and frontend/."
        )
    if not (BACKEND_DIR / "app" / "main.py").exists():
        fail("backend/app/main.py not found. Check the project structure.")
    if not (FRONTEND_DIR / "package.json").exists():
        fail("frontend/package.json not found. Check the project structure.")


def backend_deps_available() -> bool:
    try:
        import fastapi  # noqa: F401
        import pydantic  # noqa: F401
        import uvicorn  # noqa: F401
        import pydantic_settings  # noqa: F401
        import yaml  # noqa: F401
        import openai  # noqa: F401
        from google import genai  # noqa: F401
        return True
    except Exception:
        return False


def ensure_backend_deps() -> None:
    if SKIP_INSTALL:
        print("[backend] SKIP_INSTALL=1, skipping dependency check.")
        return

    if backend_deps_available():
        print("[backend] Python dependencies already available.")
        return

    banner("Installing backend dependencies")
    run_blocking(
        [sys.executable, "-m", "pip", "install", "-e", "."],
        cwd=BACKEND_DIR,
        label="backend install",
    )



def remove_nonportable_npm_lockfile() -> None:
    """Remove lock files accidentally generated against a private build registry.

    A distributed project must not contain package tarball URLs that are only
    reachable from the build environment. Deleting that lock file lets npm
    regenerate it against the public npm registry on the user's machine.
    """
    lockfile = FRONTEND_DIR / "package-lock.json"
    if not lockfile.exists():
        return

    try:
        contents = lockfile.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return

    nonportable_markers = (
        "packages.applied-caas-gateway",
        "internal.api.openai.org",
        "artifactory/api/npm/npm-public",
    )
    if not any(marker in contents for marker in nonportable_markers):
        return

    print("[frontend] Non-portable package-lock.json detected (private build registry URL).")
    print("[frontend] Removing it so npm can regenerate a public lock file...")
    try:
        lockfile.unlink()
    except OSError as exc:
        fail(f"Could not remove frontend/package-lock.json: {exc}")

def frontend_deps_available() -> bool:
    """Return True only when required runtime packages are installed locally.

    Checking only that `node_modules/` exists is insufficient after a project
    update introduces a new dependency such as @xyflow/react.
    """
    required_packages = [
        FRONTEND_DIR / "node_modules" / "next" / "package.json",
        FRONTEND_DIR / "node_modules" / "react" / "package.json",
        FRONTEND_DIR / "node_modules" / "lightweight-charts" / "package.json",
        FRONTEND_DIR / "node_modules" / "@xyflow" / "react" / "package.json",
    ]
    return all(package.exists() for package in required_packages)


def ensure_frontend_deps() -> str:
    npm = command_exists("npm")
    if not npm:
        fail(
            "npm was not found. Install Node.js first, then check `node -v` and `npm -v`."
        )

    if SKIP_INSTALL:
        print("[frontend] SKIP_INSTALL=1, skipping dependency check.")
        return npm

    remove_nonportable_npm_lockfile()

    if frontend_deps_available():
        print("[frontend] Required npm dependencies already available.")
        return npm

    banner("Installing or refreshing frontend dependencies")
    print("[frontend] New or missing dependency detected. Running npm install...")
    print("[frontend] Using the public npm registry for portable dependencies.")
    run_blocking(
        [npm, "install", "--registry=https://registry.npmjs.org/", "--no-fund", "--no-audit"],
        cwd=FRONTEND_DIR,
        label="frontend install",
    )
    return npm


def wait_for_url(url: str, timeout_sec: int, label: str) -> bool:
    print(f"[{label}] Waiting for {url} ...")
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if 200 <= response.status < 500:
                    print(f"[{label}] Ready: {url}")
                    return True
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(1)
    print(f"[{label}] Not ready after {timeout_sec}s: {url}")
    return False


def terminate_processes(processes: Iterable[subprocess.Popen]) -> None:
    for process in processes:
        if process.poll() is None:
            try:
                process.terminate()
            except Exception:
                pass

    time.sleep(2)

    for process in processes:
        if process.poll() is None:
            try:
                process.kill()
            except Exception:
                pass


def main() -> None:
    ensure_project_layout()

    banner("DecisionCanvas Studio launcher")
    print(f"Project root : {PROJECT_ROOT}")
    print(f"Backend      : http://localhost:{BACKEND_PORT}")
    print(f"Frontend     : http://localhost:{FRONTEND_PORT}")
    print(f"Python       : {sys.executable}")

    ensure_backend_deps()
    npm = ensure_frontend_deps()

    backend_env = os.environ.copy()
    backend_env["PYTHONPATH"] = str(BACKEND_DIR)

    banner("Starting backend and frontend")
    backend = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--reload",
            "--host",
            "127.0.0.1",
            "--port",
            str(BACKEND_PORT),
        ],
        cwd=str(BACKEND_DIR),
        env=backend_env,
    )

    # Give backend a short head start so frontend API calls work immediately.
    wait_for_url(f"http://localhost:{BACKEND_PORT}/health", timeout_sec=30, label="backend")

    frontend = popen(
        [npm, "run", "dev", "--", "-p", str(FRONTEND_PORT)],
        cwd=FRONTEND_DIR,
        label="frontend",
    )

    wait_for_url(f"http://localhost:{FRONTEND_PORT}", timeout_sec=60, label="frontend")

    if not NO_BROWSER:
        webbrowser.open(f"http://localhost:{FRONTEND_PORT}")

    print("\nReady.")
    print(f"Frontend: http://localhost:{FRONTEND_PORT}")
    print(f"Backend docs: http://localhost:{BACKEND_PORT}/docs")
    print("\nPress Ctrl+C here to stop both servers.")

    processes = [backend, frontend]

    def handle_stop(signum: int, frame: object) -> None:  # noqa: ARG001
        print("\nStopping servers...")
        terminate_processes(processes)
        raise SystemExit(0)

    signal.signal(signal.SIGINT, handle_stop)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, handle_stop)

    try:
        while True:
            for process, name in [(backend, "backend"), (frontend, "frontend")]:
                code = process.poll()
                if code is not None:
                    print(f"\n{name} exited with code {code}. Stopping remaining server...")
                    terminate_processes(processes)
                    raise SystemExit(code)
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping servers...")
        terminate_processes(processes)


if __name__ == "__main__":
    main()
