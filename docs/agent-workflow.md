# Agent Workflow

## Authority

| Stage | Agent | Authority |
|---|---|---|
| SCAN_PROPOSAL | GEM | Candidate nomination only |
| SETUP_PROPOSAL | GEM | Candidate plan only |
| VETO_REVIEW | GPT | Strict rejection and revisability classification |
| REVISION | GEM | One constrained revision only when permitted |
| FINAL_GATE | GPT | Final model-level risk authority |
| EXECUTION_SAFETY | App policy | Code-level veto; never bypassed by a model |
| IN_POSITION | GPT | Management against approved baseline plan |
| POSTMORTEM | GPT | Canonical closed-trade analysis candidate |

## Decision Classes

- `PASS`: model-level approval subject to application safety.
- `SOFT_WAIT`: non-executable; required confirmation has not arrived.
- `SIZE_DOWN_ONLY`: model-level approval only under stated risk constraints.
- `HARD_VETO`: terminal for the current setup; no GEM revision.
- `NONE`: no valid idea / revision.

## Revision Limit

```text
GEM Proposal → GPT VETO_REVIEW → optional GEM REVISION → GPT FINAL_GATE
```

Only one revision is permitted. `HARD_VETO` bypasses revision and proceeds only to a final inherited rejection record.

## Prompt Contract

All API prompts return JSON only. Narrative explanation belongs inside schema fields such as `reason`, `must_fix`, `evidence`, and `risk_update`, allowing the frontend to render the decision without fragile text parsing.
