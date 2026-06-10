"""Core market-data utilities (read-only).

Generic OHLCV helpers used by both the engine's live-feed loop and the package-owned
``ccxt_source`` handler. Read-only only — no order/mutating access (that lives exclusively in a
dedicated order executor, never here). Real Binance fetches go through
:mod:`app.exchange.binance_source`; offline/CI and ``demo_mode`` fall back to deterministic mock
candles. ``source_label`` (``binance`` | ``mock`` | ``mock-fallback``) is surfaced to the UI so
fake prices are never silently presented as real.
"""
from __future__ import annotations

import random

from app.config import Settings
from app.exchange import binance_source

DEFAULT_WINDOW = 150


def mock_ohlcv(symbol: str, count: int = 30) -> list[dict[str, float]]:
    """Deterministic read-only OHLCV series for previews.

    A mean-reverting pseudo-random walk seeded by the symbol so the same block always previews
    the same chart across reruns, but with a realistic mix of up/down candles and a bounded
    vertical range (not a monotonic staircase). No network, no mutating calls.
    """
    seed = sum(ord(ch) for ch in symbol) or 1
    rng = random.Random(seed)
    base = 1.0 + (seed % 50) / 25.0  # stable per-symbol anchor price
    price = base
    candles: list[dict[str, float]] = []
    for _ in range(count):
        # Per-candle return: ~2% noise pulled gently back toward the anchor so the series
        # oscillates in a band instead of trending off-screen.
        ret = rng.uniform(-0.02, 0.02) + (base - price) / base * 0.06
        o = price
        c = o * (1 + ret)
        top, bot = max(o, c), min(o, c)
        h = top * (1 + rng.uniform(0.001, 0.009))
        l = bot * (1 - rng.uniform(0.001, 0.009))
        v = round(rng.uniform(800, 2200), 1)
        candles.append({"o": round(o, 4), "h": round(h, 4), "l": round(l, 4), "c": round(c, 4), "v": v})
        price = c
    return candles


def load_market_candles(
    symbol: str, timeframe: str, window: int, settings: Settings
) -> tuple[list[dict[str, float]], str, tuple[str, str, str]]:
    """Return ``(candles, source_label, log)`` for a market source.

    Uses real read-only Binance data when ``live_market_data`` is on and we're not in
    ``demo_mode``; otherwise (or if a live fetch fails) returns deterministic mock candles.
    """
    if settings.live_market_data and not settings.demo_mode:
        try:
            candles = binance_source.fetch_ohlcv(symbol, timeframe, window)
            if candles:
                last = candles[-1]["c"]
                return candles, "binance", (
                    "info", "DATA",
                    f"Live read-only OHLCV from Binance · {symbol} {timeframe} · "
                    f"{len(candles)} candles, last={last} (no LLM call).",
                )
            raise binance_source.MarketDataError("empty candle set")
        except binance_source.MarketDataError as exc:
            return mock_ohlcv(symbol, window), "mock-fallback", (
                "warning", "DATA",
                f"Binance fetch failed for {symbol} ({exc}); showing MOCK candles. "
                "Check network/symbol or set demo_mode.",
            )
    return mock_ohlcv(symbol, window), "mock", (
        "info", "DATA",
        f"MOCK OHLCV for {symbol} {timeframe} (live_market_data off / demo_mode; no network, no LLM).",
    )
