# Data Model

## Operational Storage

### SQLite `data/app.db`

Created during runtime for application activity:

- `imported_setups`
- `agent_events`
- `annotations`
- reserved `postmortem_candidates`

### JSONL Logs `data/logs/`

Human-readable audit streams:

- `candidate_log.jsonl`
- `veto_log.jsonl`
- `final_gate_log.jsonl`
- `rejected_setup_log.jsonl`
- later: `management_log.jsonl`, `postmortem_log.jsonl`

## Long-Term Trading Memory

| File | Purpose | Routine model payload? |
|---|---|---|
| `data/history/raw/_02_ICT_Trading_History.json` | Closed executed-trade source ledger | No |
| `data/history/derived/_02_ICT_Trading_History_RuntimeMemory.json` | Compact processor output / filters | Reduced extract only |
| `data/history/derived/_02_ICT_Trading_History_FullArchive.json` | Detailed archive for matched-trade retrieval | No, conditional only |

## Pipeline Models

### `SetupInput`

Imported plan with symbol, direction, entry, structural stop, take profits, leverage, invalidation and timeout.

### `MarketPacket`

Backend-computed decision payload including ATR/risk metrics, context indicators and confirmation proxies in demo mode.

### `AgentDecision`

Generic frontend/log representation of stage-level GPT/GEM decisions.

### Provider Structured Output Models

- `GptVetoResponse`
- `GemRevisionResponse`
- `GptFinalGateResponse`

These map into generic `AgentDecision` after validation.
