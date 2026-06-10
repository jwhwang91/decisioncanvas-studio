<div align="center">

# 🧩 DecisionCanvas Studio

### Visual Multi-Agent Workflow Orchestration for Auditable, Domain-Specific Decision Governance

[![Python](https://img.shields.io/badge/Python-3.11+-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110+-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![Pydantic](https://img.shields.io/badge/Pydantic-v2-E92063?logo=pydantic&logoColor=white)](https://docs.pydantic.dev/)
[![Next.js](https://img.shields.io/badge/Next.js-React-000000?logo=nextdotjs&logoColor=white)](https://nextjs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5-3178C6?logo=typescript&logoColor=white)](https://www.typescriptlang.org/)
[![React Flow](https://img.shields.io/badge/Canvas-XYFlow%2FReact%20Flow-FF0072)](https://reactflow.dev/)
[![Status](https://img.shields.io/badge/status-active%20prototype-orange)]()
[![License](https://img.shields.io/badge/license-TBD-lightgrey)]()

*Design, inspect, and govern multi-agent AI pipelines as typed visual graphs — with explicit authority, deterministic safety gates, human-in-the-loop checkpoints, and full runtime observability.*

</div>

---

## 🎬 Demo

<!--
  Drop your demo GIF at: docs/assets/demo.gif
  Recommended: 1280px wide, < 15 MB, showing canvas wiring → run → runtime console.
-->

![DecisionCanvas Studio demo](docs/assets/demo.gif)

> _Replace the placeholder above with the recorded demo. A short loop of building a workflow, validating it, and running it through the inspector + runtime console works best._

---

## 📑 Table of Contents

- [Overview](#-overview)
- [The Problem](#-the-problem)
- [How It Works](#-how-it-works)
- [Core Design Principles](#-core-design-principles)
- [The Canvas](#-the-canvas)
- [Block Catalog](#-block-catalog)
- [Package Architecture](#-package-architecture)
- [Tech Stack](#-tech-stack)
- [Repository Structure](#-repository-structure)
- [Getting Started](#-getting-started)
- [Configuration & Safety](#-configuration--safety)
- [Project Status & Roadmap](#-project-status--roadmap)
- [License](#-license)

---

## 🔭 Overview

**DecisionCanvas Studio** is a visual environment for building multi-agent decision pipelines that you can actually *see, configure, and trust*. Instead of burying orchestration logic inside a tangle of prompts and API calls, every workflow is a graph of **typed blocks** on a canvas: data sources, parsers, AI agents, validators, safety gates, human-approval checkpoints, controlled actions, and audit logs.

<!-- Drop your project overview image at: docs/assets/overview.png -->
![DecisionCanvas Studio overview](docs/assets/overview.png)


The platform is **package-extensible** — the core engine (canvas, runtime, provider registry, validation, audit) is domain-agnostic, while domain logic lives in self-contained packages. **Trading ICT** is the first reference package; a document-oriented **Resume Optimizer** package is planned next.

> AI agents should not operate as isolated black boxes. Their inputs, authority, constraints, outputs, costs, and execution paths should be **visible, configurable, and auditable**.

---

## ❓ The Problem

Most AI applications start as a chain of prompts and API calls. As they grow, the questions that matter become impossible to answer at a glance:

| Question | Without DecisionCanvas | With DecisionCanvas |
|---|---|---|
| Which agent generated a proposal, and which approved it? | Buried in code | Visible on the canvas |
| What inputs and knowledge sources were used? | Implicit | Typed, connected edges |
| What deterministic rules were enforced? | Mixed into prompts | Dedicated safety-gate blocks |
| Which provider/model ran, and what did it cost? | Untracked | Per-call token/cost monitor |
| Which route was taken, blocked, or human-approved? | Opaque | Control edges + runtime trace |
| Can one engine serve completely different domains? | No | Yes — via packages |

DecisionCanvas makes execution **authority**, **validation**, **auditability**, and **extension boundaries** explicit and first-class.

---

## ⚙️ How It Works

Workflows are composed by dragging blocks onto a canvas and wiring **typed ports**:

```text
 Human Input / Data Source
          │
          ▼
   Parser / Transform
          │
          ▼
     Proposal Agent ───────► Token / Cost Monitor
          │
          ▼
 Validation / Safety Gate
          │
   ┌──────┴───────┐
   ▼              ▼
Revision      Human Review
   │              │
   └──────┬───────┘
          ▼
 Controlled Action / Export
          │
          ▼
   Audit Log / Outcome Memory
```

A block executes **only when all of these hold simultaneously**:

- ✅ all required **data inputs** are present,
- ✅ required **control conditions** are satisfied, and
- ✅ **policy constraints** permit it.

This is deliberately *not* "connected = runs" semantics. Data flow and execution authority are separate concerns.

---

## 🧱 Core Design Principles

### 1. Role-first orchestration
The canvas defines **responsibilities** (`Proposal`, `Validation`, `Revision`, `Final Review`, `Monitoring`, `Outcome Review`) — not model brands. Each role independently configures its **provider** (OpenAI / Gemini / Anthropic / Ollama) and **model**, so a role can be reassigned without changing graph semantics.

### 2. Typed connections
Ports describe the payload or control event a block accepts or emits, preventing invalid wiring:

```text
RawArtifact        → Document Parser
DocumentText       → Agent Context Builder
StructuredPayload  → Schema Validator
ValidationDecision → Conditional Router
ApprovedAction     → Controlled Executor
TokenUsage         → Cost Monitor
```

### 3. Data flow ≠ control flow
**Data edges** carry typed payloads. **Control edges** govern transitions, approvals, and routing. A block can receive data without being authorized to act on it.

### 4. Controlled actions over unrestricted automation
Anything that affects an external system must be explicit, reviewable, audited, and safety-gated. Custom transformation logic never silently becomes an unreviewed execution path.

### 5. Package-based domain extension
The core stays reusable. Domain assets — blocks, templates, prompts, schemas, policies, knowledge, UI — live in versioned packages.

---

## 🖥️ The Canvas

```text
┌───────────────────────────────────────────────────────────────────────┐
│ DecisionCanvas Studio                       Validate · Run · Monitor    │
├────────────────┬──────────────────────────────────────────────────────┤
│ Block Library  │                                                        │
│                │                   Workflow Canvas                      │
│ Search/Filter  │                                                        │
│ Core Blocks    │         Typed nodes, signals, routes, branches         │
│ Packages       │                                                        │
│                │                                       Floating          │
│                │                                       Inspector         │
├────────────────┴──────────────────────────────────────────────────────┤
│ Runtime Console · Events · Warnings · Agent Calls · Token/Cost Logs     │
└───────────────────────────────────────────────────────────────────────┘
```

**Canvas features**
- Drag-and-drop, resizable blocks with a searchable, package-filtered library
- Typed input/output ports with data-flow and control-flow edges
- Simulink-style orthogonal edge routing with branchable signal nets
- Floating inspector (Config / Output / Validation tabs)
- Runtime console with distinguished log types: `[DATA]` `[TRIGGER]` `[AGENT]` `[TOKEN]` `[SKIP]` `[ERROR]`
- Live data preview dock per symbol × timeframe
- Workflow validation (type compatibility, cycle detection) and persistence

---

## 📦 Block Catalog

<table>
<tr><td valign="top" width="50%">

**Inputs**
```text
Human Input (Text, Markdown,
  JSON, PDF/DOCX, CSV, Files)
```

**Parsing & Transformation**
```text
Document Parser
JSON Mapper
Context Builder
Custom Transform
Python Validator
```

**Knowledge & Memory**
```text
Knowledge Base
Runtime Memory
Archive Lookup
Policy Library
```

</td><td valign="top" width="50%">

**Agents**
```text
Generic Agent Block
  Role · Provider · Model
  Credential Reference
  Prompt · Response Schema
  Connected Knowledge/Memory
```

**Validation & Control**
```text
Schema Validator
Application Safety Gate
Human Approval Gate
Conditional Router
Manual Route Switch
```

**Observation, Audit & Actions**
```text
Runtime Console · Output Inspector
Timeline Viewer · Token/Cost Monitor
Audit Storage
Result Export · Approval-Bound Executor
```

</td></tr>
</table>

---

## 🧩 Package Architecture

The core application is reusable; domain-specific assets ship as packages rather than forks.

```text
packages/
├─ core_blocks/              # generic blocks usable by any workflow
│  ├─ package.yaml
│  └─ blocks/
│
└─ trading_ict/              # first domain reference package
   ├─ package.yaml
   ├─ blocks/
   ├─ templates/             # ready-to-load workflow graphs
   ├─ prompts/
   ├─ schemas/
   ├─ policies/              # deterministic governance & safety rules
   └─ knowledge/
```

| Resource | Purpose |
|---|---|
| `package.yaml` | Identity, version, required capabilities |
| `blocks/` | Package-specific block definitions |
| `templates/` | Ready-to-load workflow graphs |
| `prompts/` | Agent instructions |
| `schemas/` | Structured input/output contracts |
| `policies/` | Deterministic governance & safety rules |
| `knowledge/` | Optional reference materials |
| `ui/` | Presentation metadata |

> The package registry (`packages/registry.py`) is authoritative — the block library, templates, and prompt/schema resolution read from `packages/` first.

**Possible domains using the same engine:** document review & evidence-based rewriting, candidate/profile comparison, operational risk review, incident triage & postmortems, time-series monitoring with controlled decision support, and compliance-oriented human-in-the-loop automation.

---

## 🛠️ Tech Stack

| Layer | Technology |
|---|---|
| **Frontend** | Next.js · React · TypeScript |
| **Visual Canvas** | XYFlow / React Flow · lightweight-charts |
| **Backend** | FastAPI · Python 3.11+ · Uvicorn |
| **Contracts & Validation** | Pydantic v2 · pydantic-settings · JSON-schema-oriented contracts |
| **Data** | pandas · numpy · CCXT (read-only market data) |
| **Agent Providers** | OpenAI · Google Gemini · Anthropic · Ollama (provider-adapter architecture) |
| **Persistence** | SQLite · local artifact storage |
| **Deploy** | `docker-compose` · local launcher |

---

## 🗂️ Repository Structure

```text
decisioncanvas-studio/
├─ frontend/
│  └─ src/
│     ├─ studio/        # Canvas editor, inspector, runtime console, edges
│     ├─ packages/      # Frontend block catalogs
│     ├─ lib/           # Backend API integration
│     └─ types/         # Workflow & runtime types
│
├─ backend/
│  └─ app/
│     ├─ workflow_engine/  # Models, compiler (validation), runtime, templates
│     ├─ agents/           # Agent/provider routing
│     ├─ providers/        # Provider registry (OpenAI/Gemini/Anthropic/Ollama)
│     ├─ services/         # Decision pipeline, execution safety, credentials
│     ├─ exchange/         # Read-only CCXT market data
│     ├─ packages/         # Package registry
│     └─ schemas.py        # API & runtime contracts
│
├─ packages/            # Authoritative domain packages (core_blocks, trading_ict)
├─ docs/                # Architecture, data model, canvas UX, handoff specs
├─ data/                # Local runtime/user data (never committed)
├─ docker-compose.yml
├─ main.py              # All-in-one local launcher
└─ README.md
```

---

## 🚀 Getting Started

### Prerequisites
- **Python 3.11+**
- **Node.js + npm**

### Option A — All-in-one launcher (recommended)
From the repository root:

```bash
python main.py
```

This installs dependencies and starts both servers:

```text
Frontend   http://localhost:3000
Backend    http://localhost:8000
API Docs   http://localhost:8000/docs
```

Environment overrides: `BACKEND_PORT`, `FRONTEND_PORT`, `SKIP_INSTALL=1`, `NO_BROWSER=1`.

### Option B — Docker

```bash
docker compose up
```

### Option C — Run services individually

```bash
# Backend
cd backend
python -m uvicorn app.main:app --reload      # http://localhost:8000

# Frontend (separate terminal)
cd frontend
npm install
npm run dev                                  # http://localhost:3000
```

### Running tests / build

```bash
python -m pytest backend/tests -q            # backend tests
cd frontend && npm run build                 # production build + type check
```

---

## 🔒 Configuration & Safety

Create a local `.env` (based on `.env.example`). The platform is built to eventually influence external actions, so safety is enforced server-side and disabled by default.

**Key flags**

```env
demo_mode=true          # mock data everywhere
agent_mode=mock         # mock | api  (mock vs real provider calls)
allow_live_orders=false # master live-action safety gate
```

**Safety principles**
- 🔑 **Secrets are alias references only** (`OPENAI_DEFAULT`, `BINANCE_READ_ONLY`, …). Raw keys never appear in workflow JSON, package exports, or logs.
- 🧱 **Deterministic safety gates** stay separate from AI judgment and run after the final AI decision.
- 🙋 **Human approval** can be required before any controlled action.
- 🧾 **Audit records** capture meaningful workflow transitions.
- 🧪 **Custom scripts** (`python_transform`) are trusted-local only and may never submit/cancel orders, change leverage, or move assets.
- 📉 **Live actions** require simultaneous satisfaction of: final-authority PASS, safety-gate allowed, explicit human approval, `allow_live_orders=true`, a valid non-read-only credential, risk checks, and duplicate-action protection.

> Never commit `.env`, credential stores, local databases, uploaded artifacts, or runtime logs.

---

## 📈 Project Status & Roadmap

DecisionCanvas Studio is an **active prototype** (`v0.3.0`).

**Implemented / under active integration**
- Visual workflow canvas with typed model and validation
- Core block catalog + package registry foundation
- Floating configuration/output inspector and runtime console
- Generic input/artifact model and agent/provider abstraction
- Validation and controlled-action concepts

**Roadmap**

| Phase | Focus |
|---|---|
| **1 — Core Editor** | Reliable connection editing & signal routing, package-aware library, persistence/validation |
| **2 — Generic Runtime** | Node-by-node execution, typed payload propagation, control-route evaluation, per-node history, token/cost & audit aggregation |
| **3 — Package Ecosystem** | Import/export format, package manager UI, versioned manifests, capability declarations |
| **4 — Document Reference Package** | Multi-format input, evidence extraction, multi-agent revision/review, comparison & export (Resume Optimizer) |

---

## 📄 License

A license has not yet been selected. **Add an appropriate license before distributing the project or accepting external contributions.**

---

<div align="center">

*DecisionCanvas Studio explores the engineering needed to turn loosely connected AI calls into a structured, visual, auditable decision-workflow platform — role-based orchestration, typed interfaces, human-in-the-loop governance, controlled actions, runtime observability, and package extensibility.*

</div>
