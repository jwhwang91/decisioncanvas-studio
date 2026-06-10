"""Tests for the paper forward-test harness pure cores (network-free)."""
import importlib.util
import os

# The harness lives under backend/scripts (not a package); load it by path.
_PATH = os.path.join(os.path.dirname(__file__), "..", "scripts", "paper_forward_test.py")
_spec = importlib.util.spec_from_file_location("paper_forward_test", _PATH)
pft = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(pft)


def test_synth_candidate_long_is_schema_complete_with_correct_rr():
    c = pft.synth_candidate("SOLUSDT", "LONG", 100.0, 2.0, rr=2.0)
    for field in ("mode", "symbol", "direction", "grade", "entry", "stop_loss",
                  "take_profits", "invalidation", "timeout_condition"):
        assert field in c
    risk = c["entry"] - c["stop_loss"]
    reward = c["take_profits"][0]["price"] - c["entry"]
    assert c["direction"] == "LONG" and risk > 0
    assert round(reward / risk, 2) == 2.0


def test_synth_candidate_short_inverts_levels():
    c = pft.synth_candidate("SOLUSDT", "SHORT", 100.0, 2.0)
    assert c["stop_loss"] > c["entry"] > c["take_profits"][0]["price"]


def test_resolve_outcome_long_win_and_loss():
    # entry 100, sl 97, tp 106 (rr=2). A candle tagging 106 -> won +2R.
    won = pft.resolve_outcome("LONG", 100, 97, 106, [{"h": 106.5, "l": 100.0}])
    assert won[0] == "won" and won[1] == 2.0
    lost = pft.resolve_outcome("LONG", 100, 97, 106, [{"h": 101, "l": 96.9}])
    assert lost[0] == "lost" and lost[1] == -1.0


def test_resolve_outcome_short_win():
    won = pft.resolve_outcome("SHORT", 100, 103, 94, [{"h": 100.5, "l": 93.9}])
    assert won[0] == "won" and won[1] == 2.0


def test_resolve_outcome_still_open():
    res = pft.resolve_outcome("LONG", 100, 97, 106, [{"h": 101, "l": 99}])
    assert res[0] == "open" and res[1] is None


def test_resolve_outcome_sl_assumed_first_when_candle_spans_both():
    # One candle spanning both SL and TP -> conservative: stop hit first.
    res = pft.resolve_outcome("LONG", 100, 97, 106, [{"h": 107, "l": 96}])
    assert res[0] == "lost"


def test_resolve_outcome_reports_exit_timestamp():
    res = pft.resolve_outcome("LONG", 100, 97, 106, [{"h": 106.5, "l": 100.0, "t": 1700}])
    assert res[0] == "won" and res[4] == 1700  # exit_t is the triggering candle's timestamp


# ---- beta-residual benchmark ------------------------------------------------------------
_BENCH = [{"t": 0, "c": 100.0}, {"t": 10, "c": 105.0}, {"t": 20, "c": 110.0}]


def test_beta_return_long_and_short_are_signed():
    # Benchmark +10% over [0, 20]: a LONG clone profits, a SHORT clone loses the same.
    assert round(pft.beta_return("LONG", _BENCH, 0, 20), 4) == 0.1
    assert round(pft.beta_return("SHORT", _BENCH, 0, 20), 4) == -0.1


def test_beta_return_uses_close_at_or_before_window_bounds():
    # start picks close<=10 (105), end picks close<=20 (110) -> +4.76% long.
    assert round(pft.beta_return("LONG", _BENCH, 10, 20), 4) == round((110 - 105) / 105, 4)


def test_beta_residual_strips_market_drift_from_short():
    # SHORT entry 100, sl 110 -> risk_frac 0.10. Benchmark +10% over window => short beta
    # return -10% => beta_r = -0.10/0.10 = -1.0R. A trade that scored +2R has residual +3R.
    beta_r, residual_r = pft.beta_residual("SHORT", 100, 110, 2.0, _BENCH, 0, 20)
    assert beta_r == -1.0 and residual_r == 3.0


def test_beta_residual_none_on_degenerate_inputs():
    assert pft.beta_residual("LONG", 0, 1, 1.0, _BENCH, 0, 20) == (None, None)
    assert pft.beta_residual("LONG", 100, 97, 1.0, [], 0, 20) == (None, None)
