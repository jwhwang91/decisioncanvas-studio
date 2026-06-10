"""Tests for the read-only DXY source (network-free)."""
from app.exchange import dxy_source


def _rising(n=20):
    return [98.0 + i * 0.1 for i in range(n)]  # steadily strengthening dollar


def _falling(n=20):
    return [100.0 - i * 0.1 for i in range(n)]


def test_rising_dxy_is_premium_risk_off():
    state, info = dxy_source.dxy_state_from_closes(_rising())
    assert state == "PREMIUM" and info["available"] is True and info["trend_pct"] > 0


def test_falling_dxy_is_discount_risk_on():
    state, _ = dxy_source.dxy_state_from_closes(_falling())
    assert state == "DISCOUNT"


def test_flat_dxy_is_equilibrium():
    state, _ = dxy_source.dxy_state_from_closes([99.0, 99.01, 99.0, 99.02, 99.0] * 3)
    assert state == "EQUILIBRIUM"


def test_empty_series_declines():
    assert dxy_source.dxy_state_from_closes(None)[0] is None
    assert dxy_source.dxy_state_from_closes([100.0])[0] is None


def test_get_dxy_state_with_injected_fetcher():
    state, info = dxy_source.get_dxy_state(fetcher=lambda: _rising())
    assert state == "PREMIUM" and info["source"] == "yahoo"


def test_get_dxy_state_fetcher_failure_is_none():
    def boom():
        raise RuntimeError("network down")

    assert dxy_source.get_dxy_state(fetcher=boom)[0] is None
