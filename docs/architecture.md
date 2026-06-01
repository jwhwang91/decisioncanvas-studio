# Architecture

## Goal

Build a decision-governance platform for uncertain time-series data with explicit separation between proposal generation, risk authority, and application-owned state.

## High-Level Flow

```text
Static knowledge registered once in provider retrieval stores
Dynamic RuntimeMemory locally compacted per request
                              ↓
Imported or generated GEM Setup Proposal
  → GPT VETO_REVIEW
  → GEM REVISION only for revisable outcomes
  → GPT FINAL_GATE
  → Application Execution Safety Gate
  → Decision log / chart annotation / paper workflow
  → GPT IN_POSITION after verified position state
  → GPT POSTMORTEM after closed executed trade
  → validated history processor loop (not yet enabled)
```

## Static vs Dynamic Inputs

### Static knowledge

Stored under `resources/knowledge/`, then optionally registered once in OpenAI Vector Store and Gemini File Search Store:

- operational specification
- GPT runtime bridge
- theory figure captions
- theory PDF

### Dynamic per-decision context

- setup proposal
- market packet / risk metrics
- OHLCV tail and auxiliary context when available
- compact RuntimeMemory extract
- prior gate trace

The system does not attach the raw trading ledger or full archive on every call.

## Application Safety Boundary

The backend has a code-level safety gate after GPT FINAL_GATE. A model cannot make a proposal executable if application policy rejects it. The current code enforces the configured maximum estimated ROI loss at structural stop and keeps live execution disabled by default.

## Provider Integration

- OpenAI Responses API structured output adapter: GPT VETO_REVIEW and FINAL_GATE.
- Gemini structured output adapter: permitted GEM REVISION.
- Default mode remains deterministic mock/paper to allow safe frontend and pipeline demonstration without credentials.
