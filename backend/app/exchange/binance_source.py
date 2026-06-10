"""Read-only Binance market-data source (ccxt).

SAFETY (CLAUDE.md): this module is **read-only**. It exposes only OHLCV/ticker *reads* and
contains no method that can place/cancel orders, change leverage, or transfer assets. All
mutating exchange access must live in a dedicated order executor, never here.

Symbols are accepted in the user's compact form (``GRASSUSDT``) and resolved to ccxt market
symbols (``GRASS/USDT:USDT`` for USDⓈ-M perpetuals, ``BTC/USDT`` for spot). The exchange
client and its market map are created lazily and cached process-wide.
"""
from __future__ import annotations

from threading import Lock
from typing import TYPE_CHECKING

import ccxt

if TYPE_CHECKING:  # pragma: no cover - typing only
    pass


# ccxt timeframes we accept; anything else falls back to "1h".
SUPPORTED_TIMEFRAMES = {
    "1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h", "8h", "12h", "1d",
}


class MarketDataError(RuntimeError):
    """Raised when real market data cannot be retrieved (network, bad symbol, etc.)."""


_client: ccxt.binance | None = None
_client_lock = Lock()
_symbol_cache: dict[str, str] = {}


def _get_client() -> "ccxt.binance":
    """Lazily create and cache a read-only USDⓈ-M Binance client (markets loaded once)."""
    global _client
    with _client_lock:
        if _client is None:
            client = ccxt.binance(
                {"enableRateLimit": True, "timeout": 8000, "options": {"defaultType": "future"}}
            )
            client.load_markets()
            _client = client
        return _client


def resolve_symbol(raw: str) -> str:
    """Map a compact symbol (``GRASSUSDT``) to a ccxt market symbol (``GRASS/USDT:USDT``)."""
    key = (raw or "").strip().upper()
    if not key:
        raise MarketDataError("Empty market symbol.")
    if key in _symbol_cache:
        return _symbol_cache[key]

    candidates: list[str] = []
    if "/" in raw:
        candidates.append(raw)
    elif key.endswith("USDT"):
        base = key[:-4]
        candidates += [f"{base}/USDT:USDT", f"{base}/USDT"]  # perpetual first, then spot
    elif key.endswith("USD"):
        base = key[:-3]
        candidates += [f"{base}/USD:USD", f"{base}/USD"]
    else:
        candidates.append(raw)

    client = _get_client()
    for candidate in candidates:
        if candidate in client.markets:
            _symbol_cache[key] = candidate
            return candidate
    raise MarketDataError(f"Symbol '{raw}' not found on Binance (tried {candidates}).")


def fetch_ohlcv(symbol: str, timeframe: str = "1h", limit: int = 200) -> list[dict[str, float]]:
    """Fetch real OHLCV candles (read-only). Raises :class:`MarketDataError` on any failure.

    Each candle includes ``t`` — the open time in **milliseconds** — so the UI can plot a real
    time axis instead of a synthetic one. The final candle is the still-forming current bar.
    """
    tf = timeframe if timeframe in SUPPORTED_TIMEFRAMES else "1h"
    safe_limit = min(max(int(limit), 1), 1000)
    try:
        client = _get_client()
        market = resolve_symbol(symbol)
        rows = client.fetch_ohlcv(market, tf, limit=safe_limit)
    except MarketDataError:
        raise
    except Exception as exc:  # ccxt network / exchange errors
        raise MarketDataError(f"Binance fetch failed for {symbol} {tf}: {exc}") from exc

    return [
        {"t": int(r[0]), "o": float(r[1]), "h": float(r[2]),
         "l": float(r[3]), "c": float(r[4]), "v": float(r[5])}
        for r in rows
        if r and r[1] is not None
    ]
