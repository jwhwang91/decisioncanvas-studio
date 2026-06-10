"""Deterministic execution safety gate.

This is NOT an AI agent. It enforces the non-negotiable server-side guarantees from
CLAUDE.md and can never be bypassed by an agent decision:

* The Application Safety Gate only permits executable final decisions.
* The Live Exchange Order Executor requires the simultaneous satisfaction of: Final
  Authority PASS, application-safety allowed, explicit human approval, the manual route
  switch set to live, ``allow_live_orders=true``, a valid non-read-only credential, and
  duplicate-order protection.

All gating is computed here so the executor cannot accidentally route around it.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.services.regime_classifier import RISK_OFF, UNKNOWN, classify_regime

_EXECUTABLE_DECISIONS = {"PASS", "SIZE_DOWN_ONLY"}

# Regime-policy actions (deterministic overlay on the model's gate decision).
REGIME_ALLOW = "ALLOW"
REGIME_SIZE_DOWN = "SIZE_DOWN"
REGIME_VETO = "VETO"
_REGIME_SIZE_DOWN_FACTOR = 0.5


@dataclass
class SafetyResult:
    allowed: bool
    code: str
    reasons: list[str] = field(default_factory=list)
    checks: dict[str, bool] = field(default_factory=dict)


@dataclass
class RegimePolicyResult:
    """Deterministic regime conditioning for a proposed setup.

    ``action`` ∈ {ALLOW, SIZE_DOWN, VETO}. ``size_factor`` is the position multiplier to apply
    on ALLOW/SIZE_DOWN (1.0 / 0.5). The policy can only ever make a setup *more* conservative —
    it never loosens a model decision. It is conditional on regime+direction, honouring the
    runtime-memory guardrail ``global_direction_bias_is_advisory_only`` (no blanket long ban).
    """

    action: str
    regime: str
    size_factor: float
    direction: str
    reasons: list[str] = field(default_factory=list)


def evaluate_regime_policy(*, direction: str | None, context: dict | None) -> RegimePolicyResult:
    """Map (direction, macro context) → a conservative-only execution action.

    Policy (validated against the 119-trade ledger, see backend/scripts/regime_backtest.py):
      * SHORT / non-LONG     → ALLOW   (shorts are +EV across regimes in the record)
      * LONG in RISK_OFF     → VETO    (RISK_OFF_LONG: 0% win, -1.0R avg — dead bucket)
      * LONG in UNKNOWN      → SIZE_DOWN (no regime read; halve, stay in, keep collecting labels)
      * LONG in RISK_ON/NEUTRAL → ALLOW (these longs are +EV / breakeven in the record)
    """
    resolved = (direction or "").upper()
    regime = classify_regime(context or {}).regime

    if resolved != "LONG":
        return RegimePolicyResult(
            REGIME_ALLOW, regime, 1.0, resolved or "UNKNOWN",
            [f"{resolved or 'Non-long'} setup is not regime-restricted (shorts +EV across regimes)."],
        )
    if regime == RISK_OFF:
        return RegimePolicyResult(
            REGIME_VETO, regime, 0.0, resolved,
            ["LONG into a RISK_OFF regime (dollar bid / flight to stables). "
             "Historical RISK_OFF_LONG: 0% win rate, -1.0R avg. Vetoed."],
        )
    if regime == UNKNOWN:
        return RegimePolicyResult(
            REGIME_SIZE_DOWN, regime, _REGIME_SIZE_DOWN_FACTOR, resolved,
            ["LONG with no readable regime; size down 50% rather than veto — preserves "
             "opportunity and keeps labelling the UNKNOWN bucket."],
        )
    return RegimePolicyResult(
        REGIME_ALLOW, regime, 1.0, resolved,
        [f"LONG in {regime}; full size (RISK_ON/NEUTRAL longs are +EV/breakeven in the record)."],
    )


def evaluate_application_safety(*, final_decision: dict | None) -> SafetyResult:
    """Deterministic application policy gate (no AI). Only executable decisions proceed."""
    decision = (final_decision or {}).get("decision")
    # Defense-in-depth: a setup flagged VETO by the regime policy upstream can never execute,
    # even if the model decision itself is executable. Primary enforcement is the veto stage;
    # this is the deterministic backstop on the safety gate.
    if (final_decision or {}).get("regime_action") == REGIME_VETO:
        return SafetyResult(
            allowed=False,
            code="REGIME_RISK_OFF_LONG",
            reasons=["Execution halted: LONG into RISK_OFF regime is barred by regime policy."],
            checks={"executable_decision": decision in _EXECUTABLE_DECISIONS, "regime_policy": False},
        )
    if decision in _EXECUTABLE_DECISIONS:
        return SafetyResult(
            allowed=True,
            code="ALLOWED",
            reasons=[f"Final decision '{decision}' is executable under application policy."],
            checks={"executable_decision": True},
        )
    return SafetyResult(
        allowed=False,
        code="NON_EXECUTABLE_DECISION",
        reasons=[f"Final decision '{decision}' is not executable; execution halted by policy."],
        checks={"executable_decision": False},
    )


def evaluate_live_order_gate(
    *,
    final_authority_pass: bool,
    application_safety_allowed: bool,
    human_approved: bool,
    manual_route_live: bool,
    allow_live_orders: bool,
    non_read_only_credential: bool,
    duplicate_order: bool,
) -> SafetyResult:
    """Full live-order gate chain. Every condition must hold simultaneously."""
    checks = {
        "final_authority_pass": final_authority_pass,
        "application_safety_allowed": application_safety_allowed,
        "human_approved": human_approved,
        "manual_route_switch_live": manual_route_live,
        "allow_live_orders_flag": allow_live_orders,
        "non_read_only_credential": non_read_only_credential,
        "no_duplicate_order": not duplicate_order,
    }
    failed = [name for name, ok in checks.items() if not ok]
    if failed:
        return SafetyResult(
            allowed=False,
            code="LIVE_BLOCKED",
            reasons=[f"Live order blocked. Unmet conditions: {', '.join(failed)}."],
            checks=checks,
        )
    return SafetyResult(
        allowed=True,
        code="LIVE_ALLOWED",
        reasons=["All live-order safety conditions satisfied."],
        checks=checks,
    )
