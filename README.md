# DecisionCanvas Studio

**Visual Multi-Agent Workflow Orchestration for Domain-Specific Decision Governance**

DecisionCanvas Studio is a visual workflow environment for designing, inspecting, and extending multi-agent decision pipelines. It combines a block-based canvas, typed connections, configurable AI roles, deterministic validation gates, human approval checkpoints, runtime observability, and a package-oriented extension model.

> AI agents should not operate as isolated black boxes. Their inputs, authority, constraints, outputs, costs, and execution paths should be visible, configurable, and auditable.

---

## Why DecisionCanvas Studio?

Many AI applications begin as a chain of prompts and API calls. As workflows grow, important system questions become difficult to answer:

- Which agent generated a proposal, and which agent approved it?
- Which files, user inputs, or knowledge sources were used?
- What deterministic validation rules were applied?
- Which model/provider was invoked, and what did it cost?
- Which runtime route was selected, blocked, or manually approved?
- How can the same orchestration engine support completely different workflows?

DecisionCanvas Studio explores a structured approach: represent multi-agent workflows as visual graphs of typed blocks while keeping execution authority, validation, auditability, and extension boundaries explicit.

---

## Product Concept

Users compose workflows by dragging blocks onto a canvas and connecting typed ports.

```text
Human Input / Data Source
        ↓
Parser or Transform
        ↓
Proposal Agent
        ↓
Validation / Safety Gate
        ↓
Optional Revision or Human Review
        ↓
Controlled Action / Export
        ↓
Audit Log / Outcome Memory
```

The system separates reusable orchestration infrastructure from package-specific workflow assets:

```text
DecisionCanvas Studio Core
  Canvas Editor · Runtime Viewer · Provider Registry · Credential References
  Validation Framework · Audit Storage · Token/Cost Monitoring · Package Registry

Workflow Packages
  Blocks · Templates · Prompts · Schemas · Policies · Knowledge · UI Extensions
```

---

## Current Prototype Highlights

### Visual Workflow Canvas

- Drag-and-drop block placement
- Resizable blocks
- Searchable, package-filtered block library
- Typed input and output ports
- Data-flow and control-flow connection concepts
- Workflow validation and persistence foundation

### Runtime Inspection

- Floating block inspector with configuration and output views
- Runtime console for workflow events
- Live path visualization foundation
- Validation status reporting
- Token and estimated cost monitoring model for agent calls

### Agent Governance Model

- Agent roles separated from providers and models
- Architecture for multiple AI providers and local models
- Human approval checkpoints
- Deterministic validation and safety gates
- Controlled action pattern instead of unrestricted AI side effects

### Package Extensibility Foundation

- Core block package
- Package registry scaffold
- Generic human input model for structured and document-oriented workflows
- Artifact and knowledge-management foundations
- Custom transformation and validation extension direction

---

## Core Design Principles

### 1. Role-first orchestration

A workflow defines responsibilities, rather than hard-coding model brands.

```text
Proposal Agent
Validation Agent
Revision Agent
Final Review Agent
Monitoring Agent
Outcome Review Agent
```

Each role can later be assigned to a different provider or local model without redesigning the graph itself.

### 2. Typed connections

Connections are not merely visual arrows. Ports describe the kind of payload or control event a block accepts or emits.

```text
RawArtifact        → Document Parser
DocumentText       → Agent Context Builder
StructuredPayload  → Schema Validator
ValidationDecision → Conditional Router
ApprovedAction     → Controlled Executor
TokenUsage         → Cost Monitor
```

Typed ports help prevent invalid connections and support predictable runtime behavior.

### 3. Data flow and execution control are distinct

A block may receive data without being authorized to perform an action.

```text
Data edges     = payload transport
Control edges  = transitions, approvals, and execution routing
```

### 4. Controlled actions over unrestricted automation

Actions that affect an external system should be explicit, reviewable, audited, and safety-gated. Custom transformation logic should not silently become an unreviewed execution path.

### 5. Package-based domain extension

The core application remains reusable. Domain-specific workflow assets belong in packages containing their own blocks, templates, prompts, schemas, policies, knowledge, and presentation rules.

---

## Workspace Overview

The editor is designed around a visual workspace with configuration and runtime observability.

```text
┌───────────────────────────────────────────────────────────────────────┐
│ DecisionCanvas Studio                      Validate · Run · Monitor   │
├────────────────┬──────────────────────────────────────────────────────┤
│ Block Library  │                                                      │
│                │                  Workflow Canvas                     │
│ Search/Filter  │                                                      │
│ Core Blocks    │        Typed nodes, signals, routes, branches        │
│ Packages       │                                                      │
│                │                                      Floating        │
│                │                                      Inspector       │
├────────────────┴──────────────────────────────────────────────────────┤
│ Runtime Console · Events · Warnings · Agent Calls · Token/Cost Logs    │
└───────────────────────────────────────────────────────────────────────┘
```

---

## Block Model

### Inputs

Generic input blocks are intended to support different workflow domains.

```text
Human Input
  Text
  Markdown
  Structured JSON
  PDF / DOCX
  CSV
  Multiple Files
```

### Parsing and Transformation

```text
Document Parser
JSON Mapper
Context Builder
Custom Transform
Python Validator
```

### Knowledge and Memory

```text
Knowledge Base
Runtime Memory
Archive Lookup
Policy Library
```

Knowledge resources can be connected explicitly to the agents that consume them, making context usage visible and auditable.

### Agents

```text
Generic Agent Block
  Role
  Provider
  Model
  Credential Reference
  Prompt
  Response Schema
  Connected Knowledge and Memory
```

### Validation and Control

```text
Schema Validator
Application Safety Gate
Human Approval Gate
Conditional Router
Manual Route Switch
```

### Observation and Audit

```text
Runtime Console
Block Output Inspector
Timeline Viewer
Token / Cost Monitor
Audit Storage
```

### Controlled Actions

```text
Result Export
Approval-Bound Executor
Controlled External Action
```

---

## Package Architecture

DecisionCanvas Studio is designed around reusable packages rather than separate application forks.

```text
packages/
  core_blocks/
    package.yaml
    blocks/

  <domain_package>/
    package.yaml
    blocks/
    templates/
    prompts/
    schemas/
    policies/
    knowledge/
    ui/
```

A package may define:

| Resource | Purpose |
|---|---|
| `package.yaml` | Identity, version, and required capabilities |
| `blocks/` | Package-specific block definitions |
| `templates/` | Ready-to-load workflow graphs |
| `prompts/` | Agent instructions for the workflow |
| `schemas/` | Structured input/output contracts |
| `policies/` | Deterministic governance and safety rules |
| `knowledge/` | Optional reference materials |
| `ui/` | Package-specific presentation metadata |

Long-term, packages can be installed and shared as versioned bundles without requiring users to modify the application source code.

---

## Possible Applications

The same orchestration model can support many kinds of workflows:

- Document review and evidence-based rewriting
- Candidate/profile comparison workflows
- Operational risk review
- Incident triage and postmortem analysis
- Time-series monitoring and controlled decision support
- Compliance-oriented human-in-the-loop automation

For example, a document-oriented package may accept a job description, an existing resume, and user constraints, then orchestrate requirement extraction, evidence validation, revision proposals, final review, and document export—while preventing unsupported claims.

---

## Technology Stack

| Layer | Technology |
|---|---|
| Frontend | Next.js, React, TypeScript |
| Visual Canvas | XYFlow / React Flow-based workflow editor |
| Backend | FastAPI, Python |
| Validation | Pydantic and JSON-schema-oriented contracts |
| Local Persistence | SQLite and local artifact storage |
| Agent Integration | Provider-adapter architecture |
| Runtime Model | Typed blocks, events, gates, audit traces |

---

## Repository Structure

```text
decisioncanvas-studio/
├─ frontend/
│  └─ src/
│     ├─ studio/                # Canvas editor, inspector, runtime console
│     ├─ packages/              # Frontend block catalogs
│     ├─ lib/                   # Backend API integration
│     └─ types/                 # Workflow and runtime types
│
├─ backend/
│  └─ app/
│     ├─ workflow_engine/       # Graph validation and runtime foundations
│     ├─ packages/              # Package registry
│     ├─ services/              # Artifacts, credentials, knowledge, audit
│     ├─ agents/                # Agent/provider routing
│     └─ schemas.py             # API and runtime contracts
│
├─ packages/
│  └─ core_blocks/              # Public reusable block definitions
│
├─ data/                        # Local runtime/user data; not source-controlled
├─ main.py                      # Local launcher
└─ README.md
```

---

## Getting Started

### Prerequisites

- Python 3.11+
- Node.js and npm

### Launch locally

From the repository root:

```bash
python main.py
```

The launcher starts:

```text
Frontend  http://localhost:3000
Backend   http://localhost:8000
API Docs  http://localhost:8000/docs
```

### Environment configuration

Create a local `.env` based on `.env.example`. Credentials should be configured locally and referenced in workflows by alias only.

```text
Workflow stores:   OPENAI_DEFAULT
Local secret store: actual API key
```

Never commit `.env`, credential stores, local databases, uploaded artifacts, or runtime logs.

---

## Security and Safety Principles

DecisionCanvas Studio is intended for workflows that may eventually influence external actions. The public core follows these principles:

- Secrets are referenced by aliases, not embedded in workflow exports.
- Human approval can be required before controlled actions.
- Deterministic safety gates remain separate from AI judgment.
- Audit records should capture meaningful workflow transitions.
- Custom scripts should be treated as trusted-local only unless securely sandboxed.
- External actions should be explicit, reviewable, and policy-controlled.

---

## Current Status

DecisionCanvas Studio is an evolving prototype.

### Implemented or under active integration

- Visual workflow canvas
- Core block catalog and package registry foundation
- Typed workflow model
- Floating configuration/output inspector
- Runtime console foundation
- Generic input and artifact direction
- Agent/provider abstraction direction
- Validation and controlled-action concepts

### Ongoing work

- Fully generic graph execution for arbitrary user-built workflows
- Robust Simulink-style editable signal routing
- Installable package import/export
- Additional document-oriented workflow packages
- Rich runtime replay and audit views
- Secure isolation for custom code extensions

---

## Roadmap

### Phase 1 — Core Editor Stabilization

- Reliable visual connection editing and signal routing
- Package-aware block library
- Runtime inspector and console refinements
- Workflow persistence and validation

### Phase 2 — Generic Runtime Engine

- Node-by-node execution engine
- Typed payload propagation
- Control-route evaluation
- Per-node runtime output history
- Token/cost and audit event aggregation

### Phase 3 — Package Ecosystem

- Package import/export format
- Package manager UI
- Versioned package manifests
- Required credential and capability declarations

### Phase 4 — Document Workflow Reference Package

- Multi-format human input
- Document parsing and structured evidence extraction
- Multi-agent revision and review pipeline
- Document comparison and export outputs

---

## Portfolio Context

This project explores the engineering required to transform loosely connected AI calls into a structured, visual, auditable decision-workflow platform:

- role-based multi-agent orchestration
- typed interfaces and validation
- block-based visual composition
- human-in-the-loop governance
- controlled actions
- runtime observability
- provider and package extensibility

It is designed as a platform foundation rather than a fixed single-domain application.

---

## License

Add an appropriate license before distributing the project or accepting external contributions.
