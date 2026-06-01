# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## Read First

Before modifying any code, inspect actual repository state. Do not assume a feature is working because a prior patch description says it was added:

```powershell
# From repo root
git status
git branch --show-current
python -m pytest backend/tests -q
cd frontend; npm run build
```

For UI changes, start the app and manually verify critical canvas interactions in the browser — see §Canvas Wiring below.

---

## Commands

### Launch (all-in-one)
```powershell
python main.py
```
Installs dependencies, starts FastAPI on `:8000` and Next.js on `:3000`, opens browser.  
Environment overrides: `BACKEND_PORT`, `FRONTEND_PORT`, `SKIP_INSTALL=1`, `NO_BROWSER=1`.

### Backend
```powershell
# From backend/
python -m uvicorn app.main:app --reload   # dev server
python -m pytest backend/tests -q         # run all tests
python -m pytest backend/tests/test_foo.py::test_name -q  # single test
```

### Frontend
```powershell
# From frontend/
npm run dev      # Next.js dev on :3000
npm run build    # production build + type check
npm run lint     # ESLint + TypeScript
```

API docs available at `http://localhost:8000/docs`.

---

## Architecture

DecisionCanvas Studio is a **visual, package-extensible multi-agent workflow orchestration platform**. It is not a trading bot — Trading ICT is the first domain package; Resume Optimizer is a planned second.

### Core design principle

Roles, providers, and models are three separate concerns. The canvas represents execution **roles** (`RISK_GATE_AGENT`, `FINAL_AUTHORITY_AGENT`, etc.). Each role block independently configures its **provider** (OpenAI / Gemini / Anthropic / Ollama) and **model**. This separation means a role can be reassigned to a different provider without changing graph semantics.

### Data flow vs control flow

Two distinct edge types drive execution:
- **Data edges** — carry typed payloads (`MarketTimeSeries`, `SetupProposal`, `KnowledgeContext`, etc.)
- **Control edges** — govern transitions (`on_valid`, `on_approved`, `on_new_closed_candle`, etc.)

A block executes only when **all required data inputs exist AND required control conditions are satisfied AND policy constraints permit**. This is not simple "connected = runs" semantics.

### Backend (`backend/app/`)

| Module | Role |
|--------|------|
| `main.py` | FastAPI app + all route registrations |
| `config.py` | Pydantic-settings from `.env`; key flags below |
| `schemas.py` | All Pydantic models for API and runtime contracts |
| `workflow_engine/models.py` | `WorkflowNode`, `EdgeType`, `PortDefinition`, `WorkflowDefinition` |
| `workflow_engine/compiler.py` | Workflow validation (type compatibility, cycle detection) |
| `workflow_engine/templates.py` | Template load/save — reads from `packages/` first, falls back to `templates/` |
| `packages/registry.py` | Package discovery; scans `packages/*/package.yaml` |
| `agents/router.py` | Routes agent calls to the correct provider adapter |
| `providers/registry.py` | Provider catalog — OpenAI, Gemini, Anthropic, Ollama |
| `services/decision_pipeline.py` | Trading-specific orchestration (hard-coded for now; generic executor is a future milestone) |
| `services/execution_safety.py` | Deterministic safety gate; enforces `allow_live_orders`, ROI limits |
| `services/credential_store.py` | Alias-only credential management; raw secrets never leave this layer |
| `exchange/binance_source.py` | **Read-only** CCXT market data; mutating methods are in `order_executor.py` only |
| `storage.py` | SQLite (`data/app.db`) init and queries |

**Critical config flags** (set in `.env`):
```
demo_mode=true               # enables mock data everywhere
agent_mode=mock              # mock vs real API calls (mock|api)
allow_live_orders=false      # master live-order safety gate
```

### Frontend (`frontend/src/`)

| Module | Role |
|--------|------|
| `studio/WorkflowCanvas.tsx` | Main XYFlow/React Flow canvas; pan, zoom, node/edge management |
| `studio/WorkflowNodeCard.tsx` | Visual block with input/output ports and status badge |
| `studio/SimulinkEdge.tsx` | Orthogonal edge rendering (Simulink style) |
| `studio/BlockPalette.tsx` | Block library with package filter, category filter, search, drag-to-add |
| `studio/NodeConfigPanel.tsx` | Floating inspector (Config / Output / Validation tabs) |
| `studio/RuntimeConsole.tsx` | Bottom console; distinguished log types: `[DATA]` `[TRIGGER]` `[AGENT]` `[TOKEN]` `[SKIP]` `[ERROR]` |
| `studio/LiveDataPreview.tsx` | Candle preview dock per symbol × timeframe |
| `packages/coreBlocks.ts` | Core block type definitions for the palette |
| `packages/tradingIctBlocks.ts` | Trading ICT block type definitions |
| `lib/api.ts` | All backend API calls |
| `types/workflow.ts` | TypeScript counterparts to backend workflow models |

### Package system (`packages/`)

Self-contained domain extensions. Each package has `package.yaml` (metadata + block type catalog) and optionally `blocks/`, `templates/`, `prompts/`, `schemas/`, `policies/`, `knowledge/`.

```
packages/
├─ core_blocks/          # generic blocks usable by any workflow
└─ trading_ict/          # first domain package
   └─ templates/
      └─ trading_ict_manual_gate/   # active trading workflow template
```

**The package registry (`packages/registry.py`) is authoritative.** Block library, template loading, and prompt/schema resolution should read from `packages/` first.

---

## Migration State — Preserve Legacy Folders

The project is in a compatibility transition. **Do not delete these until all runtime loaders are confirmed package-aware:**

| Folder | Status |
|--------|--------|
| `packages/` | New authoritative source |
| `resources/` | Legacy fallback — preserve |
| `templates/` | Legacy fallback — preserve |
| `data/` | User runtime data — **never delete or overwrite** |

---

## Trading Workflow Semantics

The current active workflow (`trading_ict_manual_gate`) ingests external proposals rather than generating them:

```
User runs SCAN/SETUP externally in Gemini Web
→ Exports A+ Setup JSON
→ Human Input block imports JSON (treated as untrusted external proposal)
→ JSON Schema Validator
→ Risk Gate Agent (strict veto logic)
     HARD_VETO  → Rejected Setup Log only; no revision
     SOFT_WAIT  → Revision Agent (Gemini), then Final Authority
     PASS       → Final Authority Agent directly
→ Application Safety Gate (deterministic; checks ROI loss limit)
→ Human Approval Gate
→ Paper Order Executor (default) or Live Executor (gated by allow_live_orders)
→ Order/Fill Ledger → Position Lifecycle Monitor
→ Closed Candle Trigger (fires only on new decision candle, not every price tick)
→ IN_POSITION Agent → Postmortem Agent → History/Memory Update
```

**Key constraint:** Market data refresh (every 10–15 s) must never invoke LLM calls. Only the Closed Candle Trigger event may cause agent invocation. Agent blocks stream `TokenUsage` events to the `Agent Token/Cost Monitor` block.

---

## Canvas Wiring — Known History

Several canvas wiring features have been attempted in prior patches but may not work correctly at runtime. Before claiming a wire interaction feature is complete, manually verify all of:

- Source port click → preview line stays active after mouse release
- Preview line follows cursor to destination port
- Destination click creates a persisted edge
- Orthogonal segment drag (vertical segment → moves left/right; horizontal → up/down)
- Fan-out trunk drag reroutes all branch edges coherently
- Signal net highlight on branch click
- Branch delete vs full net delete

Do not use automated browser testing as a substitute for manual verification of these interactions.

---

## Safety Constraints — Non-negotiable

- `HARD_VETO` decisions must never enter the revision path; they go directly to `Rejected Setup Log`.
- The `Live Exchange Order Executor` requires simultaneous satisfaction of: Final Authority PASS, Application Safety Gate allowed, explicit Human Approval, `allow_live_orders=true`, valid non-read-only credential, risk checks, and duplicate order protection. All enforced server-side in `execution_safety.py`.
- Custom Python blocks (`python_transform`) may not submit orders, cancel orders, change leverage, or transfer assets. Treat uploaded scripts as trusted-local only.
- Credentials are alias references only (`BINANCE_READ_ONLY`, `OPENAI_DEFAULT`, etc.); raw secrets must never appear in workflow JSON, package exports, or logs.
- The CCXT read-only data source (`binance_source.py`) must never expose mutating methods. Order placement lives exclusively in `order_executor.py`.

---

## Delivery Convention

When returning code changes, provide only a patch ZIP containing changed/new files with internal paths preserved for direct overwrite. Do not repeat application/run instructions unless asked. Report:
1. Changed/new file list
2. Backend test results and frontend build results
3. Manual UI interactions actually verified
4. Honest limitations or unconnected runtime paths

---

## Key Reference Documents

Full architectural decisions, prior patch history, canvas UX specs, and the Trading ICT workflow diagram are in:

```
docs/DECISIONCANVAS_STUDIO_CLAUDE_CODE_HANDOFF.md
docs/architecture.md
docs/agent-workflow.md
docs/canvas-workflow-architecture.md
docs/data-model.md
```
