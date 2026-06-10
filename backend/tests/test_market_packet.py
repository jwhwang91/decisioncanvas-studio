"""Unit tests for the deterministic market-packet builder (network-free)."""
from app.services.market_packet import (
    atr,
    build_packet,
    classify_btc_regime,
    dominance_proxy,
    premium_discount,
    trend_return,
)


def _series(closes, *, hl=0.5):
    """Synthetic candles from a close path; high/low padded by ``hl`` around each close."""
    return [{"o": c, "h": c + hl, "l": c - hl, "c": c, "v": 100.0} for c in closes]


_UPTREND = _series([100 + i for i in range(60)])          # steady monotonic rise
_DOWNTREND = _series([160 - i for i in range(60)])         # steady monotonic fall
_FLAT = _series([100.0, 100.5, 99.5] * 20)  # chop around 100, net ~0 drift


def test_classify_btc_regime_directions():
    assert classify_btc_regime(_UPTREND) == "RISK_ON"
    assert classify_btc_regime(_DOWNTREND) == "RISK_OFF"
    assert classify_btc_regime(_FLAT) == "MIXED"


def test_classify_btc_regime_short_series_is_mixed():
    assert classify_btc_regime(_series([1, 2, 3])) == "MIXED"


def test_dominance_proxy_relative_strength():
    # BTC up, alt flat -> BTC outperforming -> dominance PREMIUM (risk-off for alts).
    assert dominance_proxy(_UPTREND, _FLAT) == "PREMIUM"
    # alt up, BTC flat -> alt outperforming -> DISCOUNT (risk-on).
    assert dominance_proxy(_FLAT, _UPTREND) == "DISCOUNT"
    # both flat -> EQUILIBRIUM.
    assert dominance_proxy(_FLAT, _FLAT) == "EQUILIBRIUM"


def test_premium_discount_location():
    assert premium_discount(_UPTREND)[0] == "PREMIUM"      # last close at range top
    assert premium_discount(_DOWNTREND)[0] == "DISCOUNT"   # last close at range bottom


def test_atr_and_trend_helpers():
    assert atr(_UPTREND) > 0
    assert round(trend_return(_series([100, 110]))) == 10


def test_build_packet_real_data_emits_regime():
    series = {"symbol": "GRASSUSDT", "timeframe": "1h", "source": "binance", "candles": _FLAT}
    setup = {"direction": "LONG"}
    packet = build_packet(series, setup, _DOWNTREND, data_is_real=True)
    assert "regime_snapshot" in packet
    assert packet["regime_snapshot"]["market_regime"] == "RISK_OFF"  # BTC downtrend
    assert packet["regime_label"] in {"RISK_OFF", "NEUTRAL", "RISK_ON"}
    assert packet["setup_direction"] == "LONG"


def test_build_packet_mock_data_omits_regime():
    series = {"symbol": "GRASSUSDT", "timeframe": "1h", "source": "mock", "candles": _UPTREND}
    packet = build_packet(series, {"direction": "LONG"}, _UPTREND, data_is_real=False)
    assert "regime_snapshot" not in packet      # never fabricate regime on mock data
    assert packet["regime_label"] == "UNKNOWN"
    assert packet["risk_metrics"]["premium_discount"] == "PREMIUM"  # metrics still computed
