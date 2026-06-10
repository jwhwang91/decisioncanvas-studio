"""Deterministic market-packet builder.

Transforms a target symbol's OHLCV series (+ the macro driver, BTC) into a compact, agent-ready
``MarketPacket``: ICT risk metrics (ATR, premium/discount location) plus a *real* market-regime
read derived from price structure. This is what finally feeds the regime classifier at proposal
time, so the RISK_OFF veto / UNKNOWN size-down policy acts on live structure instead of a blank.

Honesty constraint: regime signals are emitted ONLY when the underlying candles are real
(``data_is_real``). On mock/demo data the packet still carries risk metrics, but no regime is
fabricated — the classifier then sees UNKNOWN and the gate sizes down rather than inventing a
read. The pure functions here are network-free and unit-tested directly.

What is and isn't derivable from a crypto OHLCV feed:
* ``market_regime``  — derived from BTC's own trend + displacement (real).
* ``btc_d_state``    — a relative-strength proxy for BTC dominance (BTC return vs the alt's).
* ``usdt_d_state`` / ``dxy_state`` — NOT on a crypto exchange; left to whatever the imported
  setup supplied (merged upstream). We never fabricate them.
"""
from __future__ import annotations

from app.services.regime_classifier import classify_regime, merge_context

Candle = dict
Candles = list[Candle]


def _closes(candles: Candles) -> list[float]:
    return [float(c["c"]) for c in candles if isinstance(c, dict) and "c" in c]


def _pct(a: float, b: float) -> float:
    return (a - b) / b * 100.0 if b else 0.0


def atr(candles: Candles, period: int = 14) -> float:
    """Average true range over the last ``period`` candles (absolute price units)."""
    if len(candles) < 2:
        return 0.0
    trs: list[float] = []
    prev_close = float(candles[0]["c"])
    for c in candles[1:]:
        high, low, close = float(c["h"]), float(c["l"]), float(c["c"])
        trs.append(max(high - low, abs(high - prev_close), abs(low - prev_close)))
        prev_close = close
    window = trs[-period:] if len(trs) > period else trs
    return sum(window) / len(window) if window else 0.0


def premium_discount(candles: Candles, lookback: int = 50) -> tuple[str, float]:
    """Locate the last close within the recent dealing range (ICT premium/discount).

    Returns ``(state, ratio)`` where ratio is 0 (range low) .. 1 (range high). Upper third is
    PREMIUM, lower third DISCOUNT, middle EQUILIBRIUM.
    """
    window = candles[-lookback:] if len(candles) > lookback else candles
    if not window:
        return "UNKNOWN", 0.5
    highs = [float(c["h"]) for c in window]
    lows = [float(c["l"]) for c in window]
    hi, lo = max(highs), min(lows)
    last = float(window[-1]["c"])
    span = hi - lo
    ratio = (last - lo) / span if span else 0.5
    if ratio >= 0.66:
        return "PREMIUM", round(ratio, 3)
    if ratio <= 0.34:
        return "DISCOUNT", round(ratio, 3)
    return "EQUILIBRIUM", round(ratio, 3)


def trend_return(candles: Candles, lookback: int | None = None) -> float:
    """Percent change of close over the window (full series if lookback is None)."""
    closes = _closes(candles)
    if len(closes) < 2:
        return 0.0
    start = closes[-lookback] if lookback and len(closes) > lookback else closes[0]
    return _pct(closes[-1], start)


def classify_btc_regime(btc_candles: Candles) -> str:
    """Coarse risk regime from BTC's own structure: RISK_ON / RISK_OFF / MIXED."""
    closes = _closes(btc_candles)
    if len(closes) < 10:
        return "MIXED"
    long_ret = _pct(closes[-1], closes[0])
    sma = sum(closes) / len(closes)
    above = closes[-1] > sma
    short_ret = _pct(closes[-1], closes[-min(10, len(closes))])
    if short_ret <= -3.0 or (long_ret < -2.0 and not above):
        return "RISK_OFF"
    if short_ret >= 3.0 or (long_ret > 2.0 and above):
        return "RISK_ON"
    return "MIXED"


def dominance_proxy(btc_candles: Candles, alt_candles: Candles, lookback: int = 50) -> str:
    """BTC-dominance proxy from relative strength: PREMIUM (BTC outperforming, risk-off for
    alts) / DISCOUNT (alt outperforming, risk-on) / EQUILIBRIUM."""
    btc_ret = trend_return(btc_candles, lookback)
    alt_ret = trend_return(alt_candles, lookback)
    diff = btc_ret - alt_ret
    if diff >= 1.5:
        return "PREMIUM"
    if diff <= -1.5:
        return "DISCOUNT"
    return "EQUILIBRIUM"


def build_packet(
    series: dict,
    setup: dict,
    btc_candles: Candles,
    *,
    data_is_real: bool,
    btc_dominance_state: str | None = None,
    btc_dominance_info: dict | None = None,
    usdt_d_state: str | None = None,
    dxy_state: str | None = None,
    macro_info: dict | None = None,
) -> dict:
    """Assemble the MarketPacket. Regime signals are populated only when ``data_is_real``.

    ``btc_dominance_state`` is *true* BTC.D from CoinMarketCap when available; when None the
    builder falls back to the relative-strength dominance proxy computed from price.
    ``usdt_d_state`` (stablecoin dominance, CMC) and ``dxy_state`` (US Dollar Index) complete the
    risk-on/off macro triad; each is added to the regime read only when present.
    """
    series = series if isinstance(series, dict) else {}
    setup = setup if isinstance(setup, dict) else {}
    candles: Candles = series.get("candles") or []
    pd_state, pd_ratio = premium_discount(candles)
    atr_abs = atr(candles)
    last_close = _closes(candles)[-1] if _closes(candles) else 0.0

    packet: dict = {
        "symbol": series.get("symbol"),
        "timeframe": series.get("timeframe"),
        "source": series.get("source"),
        "n_candles": len(candles),
        "setup_direction": (setup.get("direction") or setup.get("side") or "").upper() or None,
        "risk_metrics": {
            "atr": round(atr_abs, 8),
            "atr_pct": round(_pct(last_close + atr_abs, last_close), 3) if last_close else 0.0,
            "premium_discount": pd_state,
            "range_location": pd_ratio,
        },
        "data_is_real": bool(data_is_real),
    }

    if data_is_real and candles and btc_candles:
        market_regime = classify_btc_regime(btc_candles)
        if btc_dominance_state:
            btc_d, dominance_source = btc_dominance_state, "cmc"
        else:
            btc_d, dominance_source = dominance_proxy(btc_candles, candles), "relative_strength"
        signals = {"market_regime": market_regime, "btc_d_state": btc_d}
        # USDT.D and DXY complete the macro triad when their feeds are available; the setup's own
        # context still wins (merged first) for anything it explicitly supplied.
        if usdt_d_state:
            signals["usdt_d_state"] = usdt_d_state
        if dxy_state:
            signals["dxy_state"] = dxy_state
        # regime_snapshot uses a key the classifier's merge_context() scans, so these signals
        # reach the veto/safety gate.
        packet["regime_snapshot"] = signals
        packet["btc"] = {
            "regime": market_regime,
            "dominance": btc_d,
            "dominance_source": dominance_source,
            "trend_return_pct": round(trend_return(btc_candles), 3),
        }
        if btc_dominance_info:
            packet["btc"]["dominance_detail"] = btc_dominance_info
        packet["macro"] = {"usdt_d_state": usdt_d_state, "dxy_state": dxy_state, "detail": macro_info or {}}
        packet["regime_label"] = classify_regime(merge_context(setup, {"regime_snapshot": signals})).regime
    else:
        packet["regime_label"] = "UNKNOWN"

    return packet
