"""End-to-end tests for the regime overlay wired into the veto / safety gate.

These exercise the live template (trading_ict_manual_gate) through the real engine in mock
agent mode, asserting that the deterministic regime policy conditions LONG exposure without a
blanket long ban and never loosens a decision.
"""
from app.services.execution_safety import (
    REGIME_ALLOW,
    REGIME_SIZE_DOWN,
    REGIME_VETO,
    evaluate_application_safety,
    evaluate_regime_policy,
)

from test_executor import _ict_request, _run, _status_of

_RISK_OFF = {"usdt_d_state": "PREMIUM", "dxy_state": "BULLISH", "btc_d_state": "PREMIUM"}
_RISK_ON = {"usdt_d_state": "DISCOUNT", "dxy_state": "BEARISH", "btc_d_state": "DISCOUNT"}


# --- unit: the deterministic policy ----------------------------------------------------
def test_policy_vetoes_risk_off_long():
    res = evaluate_regime_policy(direction="LONG", context=_RISK_OFF)
    assert res.action == REGIME_VETO and res.size_factor == 0.0


def test_policy_sizes_down_unknown_long():
    res = evaluate_regime_policy(direction="LONG", context={})
    assert res.action == REGIME_SIZE_DOWN and res.size_factor == 0.5


def test_policy_allows_risk_on_long_full_size():
    res = evaluate_regime_policy(direction="LONG", context=_RISK_ON)
    assert res.action == REGIME_ALLOW and res.size_factor == 1.0


def test_policy_never_restricts_shorts():
    assert evaluate_regime_policy(direction="SHORT", context=_RISK_OFF).action == REGIME_ALLOW


def test_safety_gate_blocks_regime_veto_even_if_executable():
    # A flagged RISK_OFF long must not execute even with an executable model decision.
    res = evaluate_application_safety(final_decision={"decision": "PASS", "regime_action": REGIME_VETO})
    assert res.allowed is False and res.code == "REGIME_RISK_OFF_LONG"


# --- end to end: through the engine ----------------------------------------------------
def test_risk_off_long_is_vetoed_to_rejected_log():
    setup = {"symbol": "GRASSUSDT", "direction": "LONG", "mock_decision": "PASS", "context": _RISK_OFF}
    events = _run(_ict_request(setup))
    # The model said PASS, but the regime overlay overrides to a terminal veto.
    assert _status_of(events, "rejected_log") == "node_completed"
    assert _status_of(events, "paper_executor") == "node_skipped"
    assert _status_of(events, "revision_agent") == "node_skipped"  # HARD_VETO never revises
    assert any("RISK_OFF" in e.message and e.source == "SAFETY" for e in events)


def test_unknown_long_passes_but_is_sized_down():
    setup = {"symbol": "GRASSUSDT", "direction": "LONG", "mock_decision": "PASS"}  # no context
    events = _run(_ict_request(setup))
    # PASS routing preserved (no revision loop), execution still reached, at reduced size.
    assert _status_of(events, "paper_executor") == "node_completed"
    assert _status_of(events, "revision_agent") == "node_skipped"
    assert any("size ×0.5" in e.message for e in events)


def test_risk_on_long_executes_full_size():
    setup = {"symbol": "GRASSUSDT", "direction": "LONG", "mock_decision": "PASS", "context": _RISK_ON}
    events = _run(_ict_request(setup))
    assert _status_of(events, "paper_executor") == "node_completed"
    # No size-down note for a full-size RISK_ON long.
    assert not any("size ×" in e.message for e in events)


def test_short_in_risk_off_is_unrestricted():
    setup = {"symbol": "GRASSUSDT", "direction": "SHORT", "mock_decision": "PASS", "context": _RISK_OFF}
    events = _run(_ict_request(setup))
    assert _status_of(events, "paper_executor") == "node_completed"
    assert _status_of(events, "rejected_log") == "node_skipped"
