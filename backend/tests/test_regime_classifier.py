"""Tests for the deterministic regime classifier."""
from app.services.regime_classifier import (
    NEUTRAL,
    RISK_OFF,
    RISK_ON,
    UNKNOWN,
    classify_regime,
    classify_trade,
    extract_context,
)


def test_no_signals_is_unknown():
    assert classify_regime({}).regime == UNKNOWN
    assert classify_regime({"btc_d_state": "UNKNOWN", "dxy_state": "CLEAR"}).regime == UNKNOWN


def test_direct_risk_off_label_dominates():
    res = classify_regime({"market_regime": "ALTCOIN_DEATH_SPIRAL"})
    assert res.regime == RISK_OFF
    assert res.score < 0


def test_direct_risk_on_label():
    assert classify_regime({"market_regime": "RISK_ON"}).regime == RISK_ON


def test_dollar_bid_and_stable_flight_is_risk_off():
    # DXY premium (dollar bid) + USDT.D premium (flight to stables) + BTC.D premium.
    res = classify_regime(
        {"dxy_state": "PREMIUM", "usdt_d_state": "BULLISH", "btc_d_state": "PREMIUM"}
    )
    assert res.regime == RISK_OFF
    assert res.confidence == 3


def test_alt_season_proxies_are_risk_on():
    # Stables weak + dollar weak + BTC.D discount => alts bid.
    res = classify_regime(
        {"usdt_d_state": "DISCOUNT", "dxy_state": "BEARISH", "btc_d_state": "DISCOUNT"}
    )
    assert res.regime == RISK_ON


def test_mixed_signals_resolve_neutral():
    # One risk-on proxy vs one risk-off proxy below threshold => NEUTRAL.
    res = classify_regime({"usdt_d_state": "DISCOUNT", "dxy_state": "BULLISH"})
    assert res.regime == NEUTRAL


def test_inverse_ok_usdt_reads_risk_on():
    assert classify_regime({"usdt_d_state": "INVERSE_OK"}).score > 0


def test_case_and_whitespace_tolerant():
    assert classify_regime({"market_regime": "  risk_on  "}).regime == RISK_ON


def test_extract_context_prefers_snapshot_over_legacy():
    trade = {
        "regime_snapshot": {"market_regime": "RISK_OFF", "session": "UNKNOWN"},
        "context": {"market_regime": "RISK_ON", "session": "NY_PM"},
    }
    ctx = extract_context(trade)
    assert ctx["market_regime"] == "RISK_OFF"  # snapshot wins
    assert ctx["session"] == "NY_PM"  # legacy fills the blank


def test_classify_trade_end_to_end():
    trade = {"regime_snapshot": {"market_regime": "BEARISH", "dxy_state": "PREMIUM"}}
    assert classify_trade(trade).regime == RISK_OFF
