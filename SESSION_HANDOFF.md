# DecisionCanvas Studio — Session Handoff

## Current Objective
Prepare DecisionCanvas Studio for public GitHub release as a generic, package-extensible multi-agent workflow platform. The Trading ICT domain package is private-local only.

## Status
Public core separation **complete**. In-app package manager with dynamic block loading **complete**. Git not yet initialized.

---

## Completed Work

### 1. Public / Private Separation
- All Trading ICT assets moved to `_private/packages/trading_ict/` (gitignored)
- `_private/` structure is now a clean package store — no backend/frontend source files in it
- Public core has only `packages/core_blocks/` and the `hello_agent_pipeline` sample workflow
- `.gitignore` covers `_private/`, `data/`, secrets, legacy folders, patch artifacts

### 2. Backend (generic, no trading code)
- `backend/app/main.py` — 15 generic routes + 4 new package manager routes (see below)
- `backend/app/config.py` — `private_packages_dir: Path = PROJECT_ROOT / "_private" / "packages"` (absolute)
- `backend/app/schemas.py` — generic models only + `PackageActionResult`
- `backend/app/storage.py` — single `workflow_projects` table only
- `backend/app/packages/registry.py` — added `get_package_blocks()`, `list_available_packages()`, `install_package()`, `uninstall_package()`

### 3. Package Manager API (new routes)
| Route | Purpose |
|-------|---------|
| `GET /api/blocks` | Returns block definitions from all installed packages' `blocks/catalog.json` |
| `GET /api/packages/available` | Lists packages in `_private/packages/` not yet installed |
| `POST /api/packages/{id}/install` | Copies package from `_private/packages/` → `packages/` |
| `DELETE /api/packages/{id}` | Removes package from `packages/` (refuses `core_blocks`) |

### 4. Frontend
- `frontend/src/studio/BlockPalette.tsx` — fetches `/api/blocks` on mount, converts JSON → `BlockTemplate`, merges with static core blocks dynamically; `execution` added to category filter
- `frontend/src/studio/PackageManagerModal.tsx` — modal with Installed/Available sections, Install/Uninstall/Load Template buttons
- `frontend/src/lib/api.ts` — `fetchPackageBlocks()`, `fetchAvailablePackages()`, `installPackage()`, `uninstallPackage()` all use the `request()` helper (not bare `fetch`) so they hit `localhost:8000`
- `frontend/src/types/workflow.ts` — added `AvailablePackageInfo`, `PackageActionResult`
- `frontend/src/app/page.tsx` — canvas only, no trading dashboard
- `frontend/src/studio/blockCatalog.ts` — core blocks only

### 5. Trading ICT Block Catalog
- `packages/trading_ict/blocks/catalog.json` — full block definitions for 8 ICT-specific block types: `ccxt_source`, `closed_candle_trigger`, `memory`, `archive_lookup`, `paper_order_executor`, `live_exchange_executor`, `order_fill_ledger`, `position_lifecycle_monitor`
- `_private/packages/trading_ict/blocks/catalog.json` — synced (so future installs get real blocks)

---

## Validation Results
- **Backend tests:** 5/5 passed (`python -m pytest backend/tests -q`)
- **Frontend build:** Clean, no TypeScript errors (`npm run build`)
- **`GET /api/blocks`:** Returns all 8 Trading ICT blocks when package is installed
- **`GET /api/packages/available`:** Returns Trading ICT Pack when not installed

---

## Important Constraints
- `data/` at project root is NEVER touched — contains live credentials at `data/secrets/credentials.json`
- `private_packages_dir` must stay an **absolute Path** in config (relative strings break when uvicorn runs from `backend/`)
- All API functions in `api.ts` must use the `request()` helper (prepends `http://localhost:8000`), NOT bare `fetch()`
- `core_blocks` package cannot be uninstalled (enforced in `uninstall_package()`)
- No git repo initialized yet — `.gitignore` is present and correct, but `git init` has not been run

---

## Known Risks / Unfinished Items

### Must fix before first public commit
1. **`backend/data/history/`** — three Trading ICT history JSON files are in the public tree (`_02_ICT_Trading_History*.json`). The `.gitignore` only covers root `data/`, not `backend/data/`. Move to `_private/` or add `backend/data/` to `.gitignore`.
2. **`backend/examples/setup_GRASSUSDT_short.json`** — trading-specific example setup in the public tree. Move to `_private/` or delete.
3. **`backend/scripts/`** — three trading-specific scripts (`register_gemini_knowledge.py`, `register_openai_knowledge.py`, `preview_runtime_memory_extract.py`) reference private knowledge infrastructure. Move to `_private/` or remove.
4. **`CLAUDE.md`** — still contains trading-specific sections (Trading Workflow Semantics, Canvas Wiring history referencing ICT template, HARD_VETO safety constraints). Review and trim for public release.
5. **`.env.example`** — referenced in `.gitignore` as safe to commit but does not exist. Create it to guide contributors.

### Architecture gaps (not blocking release)
- **No generic workflow executor** — canvas is a design tool only; `hello_agent_pipeline` cannot actually run. `backend/app/agents/` module is empty. Building a generic executor is the next major milestone.
- **PackageManagerModal "Load Template"** — closes the modal but doesn't actually trigger template load in `WorkflowCanvas`. A callback/event from the modal to `WorkflowCanvas` is needed.
- **`window.location.reload()`** after package install — works but crude. A proper state refresh (re-fetch blocks + packages without reload) would be better.

---

## Next Recommended Steps

```
# 1. Fix the three public-release risks
mv backend/data/history _private/data/history
mv backend/examples _private/examples
mv backend/scripts _private/scripts
# Add to .gitignore: backend/data/, backend/examples/, backend/scripts/

# 2. Create .env.example
# Copy .env structure with all keys set to empty strings

# 3. Trim CLAUDE.md for public release
# Remove: Trading Workflow Semantics, Canvas Wiring ICT history, HARD_VETO safety section

# 4. Initialize git
cd <repo_root>
git init
git add .gitignore
git add .
git status  # verify data/ and _private/ are excluded
git commit -m "Initial public release: DecisionCanvas Studio core platform"

# 5. Next feature milestone: generic workflow executor
# Entry point: backend/app/workflow_engine/executor.py
# Should iterate compiled_order from the compiler, invoke agent blocks via a provider adapter
```

---

## Key File Map
| File | Purpose |
|------|---------|
| `backend/app/main.py` | FastAPI app, all routes |
| `backend/app/config.py` | Settings — note `private_packages_dir` is absolute Path |
| `backend/app/packages/registry.py` | Package discovery, install, uninstall, block catalog reading |
| `backend/app/workflow_engine/compiler.py` | Workflow validation and compile order |
| `packages/core_blocks/` | Public core blocks + `hello_agent_pipeline` template |
| `packages/trading_ict/` | Installed Trading ICT package (gitignored) |
| `_private/packages/trading_ict/` | Source of truth for Trading ICT — copy here to reinstall |
| `frontend/src/studio/BlockPalette.tsx` | Block palette — fetches package blocks dynamically |
| `frontend/src/studio/PackageManagerModal.tsx` | In-app package install/uninstall UI |
| `frontend/src/lib/api.ts` | All backend API calls — always use `request()` helper |
| `frontend/src/studio/WorkflowCanvas.tsx` | Main canvas — XYFlow + Simulink edges |
