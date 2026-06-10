"""Read-only macro dominance source (CoinMarketCap global metrics).

Provides *true* Bitcoin dominance (BTC.D) for the regime read, replacing the relative-strength
proxy in :mod:`app.services.market_packet`. Rising BTC.D drains altcoin liquidity → risk-off for
alt longs (``PREMIUM``); falling BTC.D → alts bid (``DISCOUNT``).

SAFETY / design:
* Read-only. One GET to the global-metrics endpoint; no trading surface.
* Optional. Without an API key (or on any network/HTTP error) every entry point returns
  ``None`` so the caller transparently falls back to the proxy — the gate never hard-fails.
* Cached process-wide with a TTL: BTC.D moves slowly and CMC credits are finite, so we do not
  fetch on every proposal.
* stdlib ``urllib`` only (``requests`` is not a backend dependency).
"""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from threading import Lock

_CMC_URL = "https://pro-api.coinmarketcap.com/v1/global-metrics/quotes/latest"
_CACHE_TTL = 300.0  # seconds
_DEADBAND = 0.15    # 24h dominance change (pct points) below which we call it EQUILIBRIUM

_cache: dict = {"ts": 0.0, "metrics": None}
_lock = Lock()


def fetch_global_metrics(api_key: str, *, timeout: float = 8.0, now: float | None = None) -> dict | None:
    """Fetch latest global metrics from CMC. Returns a small dict or ``None`` on any failure.

    Cached for ``_CACHE_TTL`` seconds. ``now`` is injectable for testing.
    """
    stamp = now if now is not None else time.time()
    with _lock:
        if _cache["metrics"] is not None and stamp - _cache["ts"] < _CACHE_TTL:
            return _cache["metrics"]

    request = urllib.request.Request(
        _CMC_URL,
        headers={"X-CMC_PRO_API_KEY": api_key, "Accepts": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None

    data = (payload or {}).get("data") or {}
    btc_d = data.get("btc_dominance")
    if not isinstance(btc_d, (int, float)):
        return None
    quote = (data.get("quote") or {}).get("USD") or {}
    metrics = {
        "btc_dominance": float(btc_d),
        "btc_dominance_24h_change": data.get("btc_dominance_24h_percentage_change"),
        "eth_dominance": data.get("eth_dominance"),
        # For USDT.D (stablecoin dominance): its direction is approximated from how stablecoin
        # market cap moved relative to the whole market over 24h (both fields live on quote.USD).
        "stablecoin_market_cap": quote.get("stablecoin_market_cap"),
        "stablecoin_24h_change": quote.get("stablecoin_24h_percentage_change"),
        "total_market_cap": quote.get("total_market_cap"),
        "total_market_cap_24h_change": quote.get("total_market_cap_yesterday_percentage_change"),
    }
    with _lock:
        _cache["metrics"] = metrics
        _cache["ts"] = stamp
    return metrics


def dominance_state_from_metrics(metrics: dict | None) -> tuple[str | None, dict]:
    """Map global metrics → a ``btc_d_state`` token from the 24h dominance trend (pure).

    Rising dominance → ``PREMIUM`` (risk-off for alts), falling → ``DISCOUNT`` (risk-on), within
    the deadband → ``EQUILIBRIUM``. Returns ``(None, info)`` when the 24h trend is unavailable —
    a single dominance snapshot has no direction, so we decline to guess.
    """
    if not metrics:
        return None, {"source": "cmc", "available": False}
    change = metrics.get("btc_dominance_24h_change")
    info = {
        "source": "cmc",
        "available": True,
        "btc_dominance": metrics.get("btc_dominance"),
        "btc_dominance_24h_change": change,
    }
    if not isinstance(change, (int, float)):
        return None, info
    if change >= _DEADBAND:
        return "PREMIUM", info
    if change <= -_DEADBAND:
        return "DISCOUNT", info
    return "EQUILIBRIUM", info


def stablecoin_state_from_metrics(metrics: dict | None) -> tuple[str | None, dict]:
    """Map global metrics → a ``usdt_d_state`` token (stablecoin dominance trend; pure).

    Stablecoin dominance ≈ stablecoin_mc / total_mc. Its 24h direction is approximated by how
    stablecoin market cap moved versus the total market: if stables grew faster than the market,
    dominance rose → capital fled to stables → ``PREMIUM`` (risk-off). The inverse → ``DISCOUNT``
    (risk-on). Returns ``(None, info)`` when either 24h change is unavailable.
    """
    if not metrics:
        return None, {"source": "cmc", "available": False}
    stable_change = metrics.get("stablecoin_24h_change")
    market_change = metrics.get("total_market_cap_24h_change")
    info = {
        "source": "cmc",
        "available": True,
        "stablecoin_market_cap": metrics.get("stablecoin_market_cap"),
        "stablecoin_24h_change": stable_change,
        "total_market_cap_24h_change": market_change,
    }
    if not isinstance(stable_change, (int, float)) or not isinstance(market_change, (int, float)):
        return None, info
    dominance_trend = stable_change - market_change  # >0 → stables outgrew market → USDT.D up
    info["usdt_dominance_trend"] = round(dominance_trend, 4)
    if dominance_trend >= _DEADBAND:
        return "PREMIUM", info
    if dominance_trend <= -_DEADBAND:
        return "DISCOUNT", info
    return "EQUILIBRIUM", info


def get_macro_states(api_key: str | None, *, fetcher=None) -> tuple[dict, dict]:
    """Resolve BTC.D and USDT.D states from one cached CMC call.

    Returns ``(states, info)`` where ``states`` may contain ``btc_d_state`` / ``usdt_d_state``
    (omitted when not derivable). ``info`` carries provenance/detail. Never raises.
    """
    if not api_key:
        return {}, {"source": "none", "available": False}
    fetch = fetcher or fetch_global_metrics
    try:
        metrics = fetch(api_key)
    except Exception:
        return {}, {"source": "cmc", "available": False}
    btc_state, btc_info = dominance_state_from_metrics(metrics)
    usdt_state, usdt_info = stablecoin_state_from_metrics(metrics)
    states: dict = {}
    if btc_state:
        states["btc_d_state"] = btc_state
    if usdt_state:
        states["usdt_d_state"] = usdt_state
    return states, {"btc_d": btc_info, "usdt_d": usdt_info}


def get_btc_dominance_state(api_key: str | None, *, fetcher=None) -> tuple[str | None, dict]:
    """High-level entry: resolve a ``btc_d_state`` from true BTC.D, or ``(None, info)``.

    ``fetcher`` is injectable so tests never hit the network; resolved at call time (not bound
    as a default) so the module-level ``fetch_global_metrics`` can be swapped/patched.
    """
    if not api_key:
        return None, {"source": "none", "available": False}
    fetch = fetcher or fetch_global_metrics
    try:
        metrics = fetch(api_key)
    except Exception:  # defensive: never let a data fetch break the gate
        return None, {"source": "cmc", "available": False}
    return dominance_state_from_metrics(metrics)
