"""Tests for the read-only CoinMarketCap dominance source (network-free)."""
from app.exchange import dominance_source
from app.services.market_packet import build_packet


def test_state_rising_dominance_is_premium():
    state, info = dominance_source.dominance_state_from_metrics(
        {"btc_dominance": 55.0, "btc_dominance_24h_change": 0.8}
    )
    assert state == "PREMIUM" and info["available"] is True


def test_state_falling_dominance_is_discount():
    state, _ = dominance_source.dominance_state_from_metrics(
        {"btc_dominance": 55.0, "btc_dominance_24h_change": -0.8}
    )
    assert state == "DISCOUNT"


def test_state_within_deadband_is_equilibrium():
    state, _ = dominance_source.dominance_state_from_metrics(
        {"btc_dominance": 55.0, "btc_dominance_24h_change": 0.05}
    )
    assert state == "EQUILIBRIUM"


def test_state_without_trend_declines_to_guess():
    state, info = dominance_source.dominance_state_from_metrics({"btc_dominance": 55.0})
    assert state is None and info["btc_dominance"] == 55.0


def test_no_api_key_returns_none():
    state, info = dominance_source.get_btc_dominance_state(None)
    assert state is None and info["source"] == "none"


def test_injected_fetcher_resolves_state():
    fake = lambda key: {"btc_dominance": 60.0, "btc_dominance_24h_change": 1.2}  # noqa: E731
    state, info = dominance_source.get_btc_dominance_state("KEY", fetcher=fake)
    assert state == "PREMIUM" and info["source"] == "cmc"


def test_fetcher_failure_falls_back_to_none():
    def boom(key):
        raise RuntimeError("network down")

    state, info = dominance_source.get_btc_dominance_state("KEY", fetcher=boom)
    assert state is None and info["available"] is False


def test_stablecoin_state_rising_dominance_is_premium():
    # Stables grew faster than the market -> USDT.D up -> flight to stables -> PREMIUM (risk-off).
    state, info = dominance_source.stablecoin_state_from_metrics(
        {"stablecoin_24h_change": 1.0, "total_market_cap_24h_change": -1.0}
    )
    assert state == "PREMIUM" and info["usdt_dominance_trend"] == 2.0


def test_stablecoin_state_falling_dominance_is_discount():
    state, _ = dominance_source.stablecoin_state_from_metrics(
        {"stablecoin_24h_change": -0.5, "total_market_cap_24h_change": 1.5}
    )
    assert state == "DISCOUNT"


def test_stablecoin_state_missing_change_declines():
    assert dominance_source.stablecoin_state_from_metrics({"stablecoin_market_cap": 1e11})[0] is None


def test_get_macro_states_returns_both_dominances():
    fake = lambda key: {  # noqa: E731
        "btc_dominance": 54.0, "btc_dominance_24h_change": 0.9,
        "stablecoin_24h_change": 1.2, "total_market_cap_24h_change": -0.8,
    }
    states, info = dominance_source.get_macro_states("KEY", fetcher=fake)
    assert states == {"btc_d_state": "PREMIUM", "usdt_d_state": "PREMIUM"}
    assert info["btc_d"]["source"] == "cmc"


def test_get_macro_states_no_key_is_empty():
    states, info = dominance_source.get_macro_states(None)
    assert states == {} and info["source"] == "none"


def test_build_packet_prefers_true_btc_dominance_over_proxy():
    series = {"symbol": "GRASSUSDT", "timeframe": "1h", "source": "binance",
              "candles": [{"o": 1, "h": 1.1, "l": 0.9, "c": 1.0, "v": 1} for _ in range(60)]}
    btc = [{"o": 100 - i, "h": 100 - i + 0.5, "l": 100 - i - 0.5, "c": 100 - i, "v": 1} for i in range(60)]
    packet = build_packet(series, {"direction": "LONG"}, btc, data_is_real=True,
                          btc_dominance_state="DISCOUNT",
                          btc_dominance_info={"source": "cmc", "btc_dominance": 52.0},
                          usdt_d_state="PREMIUM", dxy_state="PREMIUM")
    assert packet["btc"]["dominance"] == "DISCOUNT"          # CMC value, not the proxy
    assert packet["btc"]["dominance_source"] == "cmc"
    assert packet["regime_snapshot"]["btc_d_state"] == "DISCOUNT"
    # Full macro triad reaches the classifier's signal set.
    assert packet["regime_snapshot"]["usdt_d_state"] == "PREMIUM"
    assert packet["regime_snapshot"]["dxy_state"] == "PREMIUM"
