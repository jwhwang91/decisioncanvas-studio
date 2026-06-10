"""Read-only US Dollar Index (DXY) source for the macro regime read.

A bid dollar drains risk assets → risk-off (``PREMIUM``); a falling dollar → risk-on
(``DISCOUNT``). DXY is a traditional FX index (not on any crypto venue or CoinMarketCap), so it
is fetched from the keyless Yahoo Finance chart API as daily EOD closes.

SAFETY / design (mirrors :mod:`app.exchange.dominance_source`):
* Read-only, optional, non-blocking: any network/parse failure returns ``None`` and the caller
  proceeds without a DXY signal — the gate never hard-fails.
* TTL-cached (DXY is daily EOD; no point refetching intraday).
* stdlib ``urllib`` only; no API key required.

Note: Yahoo's chart endpoint is unofficial. It is used here only as a best-effort read-only
macro signal with a graceful fallback; swap ``fetch_dxy_closes`` for a licensed feed if needed.
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from threading import Lock

_DXY_URL = "https://query1.finance.yahoo.com/v8/finance/chart/DX-Y.NYB?range=1mo&interval=1d"
_CACHE_TTL = 3600.0   # seconds; DXY is daily EOD
_LOOKBACK = 10        # sessions used for the trend read
_DEADBAND = 0.25      # percent change below which DXY is called EQUILIBRIUM

_cache: dict = {"ts": 0.0, "closes": None}
_lock = Lock()


def fetch_dxy_closes(*, timeout: float = 8.0, now: float | None = None) -> list[float] | None:
    """Fetch recent daily DXY closes from Yahoo. Returns a list or ``None`` on any failure."""
    stamp = now if now is not None else time.time()
    with _lock:
        if _cache["closes"] is not None and stamp - _cache["ts"] < _CACHE_TTL:
            return _cache["closes"]

    request = urllib.request.Request(_DXY_URL, headers={"User-Agent": "Mozilla/5.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        result = payload["chart"]["result"][0]
        raw = result["indicators"]["quote"][0]["close"]
    except (urllib.error.URLError, TimeoutError, ValueError, OSError, KeyError, IndexError, TypeError):
        return None

    closes = [float(c) for c in raw if isinstance(c, (int, float))]
    if len(closes) < 2:
        return None
    with _lock:
        _cache["closes"] = closes
        _cache["ts"] = stamp
    return closes


def dxy_state_from_closes(closes: list[float] | None, *, lookback: int = _LOOKBACK) -> tuple[str | None, dict]:
    """Map a DXY close series → a ``dxy_state`` token from its recent trend (pure).

    Rising dollar → ``PREMIUM`` (risk-off), falling → ``DISCOUNT`` (risk-on), flat → EQUILIBRIUM.
    """
    if not closes or len(closes) < 2:
        return None, {"source": "yahoo", "available": False}
    start = closes[-lookback] if len(closes) > lookback else closes[0]
    change = (closes[-1] - start) / start * 100.0 if start else 0.0
    info = {"source": "yahoo", "available": True, "dxy": round(closes[-1], 3), "trend_pct": round(change, 3)}
    if change >= _DEADBAND:
        return "PREMIUM", info
    if change <= -_DEADBAND:
        return "DISCOUNT", info
    return "EQUILIBRIUM", info


def get_dxy_state(*, fetcher=None) -> tuple[str | None, dict]:
    """High-level entry: resolve a ``dxy_state``, or ``(None, info)``. ``fetcher`` is injectable."""
    fetch = fetcher or fetch_dxy_closes
    try:
        closes = fetch()
    except Exception:  # defensive: never let a data fetch break the gate
        return None, {"source": "yahoo", "available": False}
    return dxy_state_from_closes(closes)
