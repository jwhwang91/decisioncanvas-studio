"""Deterministic market-regime classifier.

This is NOT an AI agent. It maps the macro context that the application already captures
per setup (USDT.D / DXY / BTC.D state, plus any supplied market/macro regime label) into a
coarse, adaptive risk regime: ``RISK_ON`` / ``RISK_OFF`` / ``NEUTRAL`` / ``UNKNOWN``.

Why coarse: the closed-trade history (~114 scored trades) is too small to support fine
regime buckets without curve-fitting. The runtime-memory guardrails make this explicit:

    minimum_sample_for_actionable_bias: 3
    global_direction_bias_is_advisory_only: True
    market_regime_is_adaptive: True

The label is produced from *mechanism*, never from trade outcomes, so it is safe to use as a
conditioning key for the veto / size-down gate without look-ahead. Capital fleeing into
stablecoins (USDT.D up), a bid dollar (DXY up), or rising BTC dominance are all risk-off for
altcoin longs; the inverse is risk-on. Direct market/macro regime labels, when present, carry
the most weight.

The classifier is intentionally tolerant of the messy, free-text state values that appear in
the historical ledger (e.g. ``PREMIUM``, ``Bullish``, ``INVERSE_OK``, ``DOLLAR_BID``).
"""
from __future__ import annotations

from dataclasses import dataclass, field

RISK_ON = "RISK_ON"
RISK_OFF = "RISK_OFF"
NEUTRAL = "NEUTRAL"
UNKNOWN = "UNKNOWN"

# Score threshold (in signed "risk-on points") required to leave NEUTRAL.
_DECISION_THRESHOLD = 1.5


@dataclass
class RegimeResult:
    """Outcome of a regime classification.

    ``regime`` is the coarse label. ``score`` is signed: positive = risk-on, negative =
    risk-off. ``confidence`` is the count of independent signals that contributed.
    """

    regime: str
    score: float = 0.0
    confidence: int = 0
    signals: dict[str, str] = field(default_factory=dict)
    reasons: list[str] = field(default_factory=list)


def _norm(value: object) -> str:
    return str(value).strip().upper() if value is not None else ""


def _is_blank(token: str) -> bool:
    return token in {"", "UNKNOWN", "N/A", "NONE", "MISSING", "CLEAR", "NORMAL", "NEUTRAL"}


def _match(token: str, needles: tuple[str, ...]) -> bool:
    return any(n in token for n in needles)


# Each scorer returns a signed contribution: +risk_on, -risk_off, 0 if uninformative.
# Weights: direct regime labels dominate (2.0); the dominance/dollar proxies are 1.0 each.

def _score_usdt_d(token: str) -> float:
    # USDT dominance. Rising/strong stables => capital leaving alts => RISK_OFF.
    if _is_blank(token):
        return 0.0
    if _match(token, ("DISCOUNT", "BEARISH", "FALLING", "RESISTANCE", "REJECTION", "INVERSE_OK")):
        return 1.0  # stables weak / rejected => alts bid => risk-on
    if _match(token, ("PREMIUM", "BULLISH", "SUPPORT", "RISING", "EXPANSION")):
        return -1.0  # flight to stables => risk-off
    return 0.0


def _score_dxy(token: str) -> float:
    # US Dollar. Bid dollar => RISK_OFF for crypto.
    if _is_blank(token):
        return 0.0
    if _match(token, ("DISCOUNT", "BEARISH", "FALLING")):
        return 1.0
    if _match(token, ("PREMIUM", "BULLISH", "BID")):
        return -1.0
    return 0.0


def _score_btc_d(token: str) -> float:
    # BTC dominance. Rising BTC.D drains altcoin liquidity => RISK_OFF for alt longs.
    if _is_blank(token):
        return 0.0
    if _match(token, ("DISCOUNT", "BEARISH")):
        return 1.0
    if _match(token, ("PREMIUM", "BULLISH", "ELEVATED", "ABSORPTION", "EXPANSION")):
        return -1.0
    return 0.0


def _score_market_regime(token: str) -> float:
    if _is_blank(token):
        return 0.0
    if _match(token, ("RISK_ON", "BULLISH", "TRENDING_UP", "ACCUMULATION")):
        return 2.0
    if _match(
        token,
        ("RISK_OFF", "BEARISH", "DISTRIBUTION", "DEATH_SPIRAL", "RESTRICTED", "VOLATILE"),
    ):
        return -2.0
    if _match(token, ("TRENDING",)):
        return 1.0  # unqualified trend => mild risk-on lean
    return 0.0


def _score_macro_regime(token: str) -> float:
    if _is_blank(token):
        return 0.0
    if _match(token, ("RISK_ON",)):
        return 2.0
    if _match(token, ("RISK_OFF", "DOLLAR_BID", "DOMINANCE_EXPANSION", "EVENT", "BLACKOUT")):
        return -2.0
    return 0.0


_SCORERS = {
    "market_regime": _score_market_regime,
    "macro_regime": _score_macro_regime,
    "usdt_d_state": _score_usdt_d,
    "dxy_state": _score_dxy,
    "btc_d_state": _score_btc_d,
}


_SIGNAL_KEYS = ("market_regime", "macro_regime", "usdt_d_state", "dxy_state", "btc_d_state")
# Sub-dicts under which runtime payloads (setup proposals, market packets) commonly nest the
# macro context. Scanned in addition to the top level so the gate finds signals wherever they sit.
_NEST_KEYS = ("regime_snapshot", "context", "regime", "macro", "market_context")


def extract_context(trade: dict) -> dict:
    """Merge the per-trade macro context from the ledger's two possible carriers.

    ``regime_snapshot`` (canonical, schema v5) takes precedence over the legacy ``context``
    block; blank/unknown values never overwrite a real one.
    """
    merged: dict[str, str] = {}
    for source in ("regime_snapshot", "context"):
        block = trade.get(source) or {}
        if not isinstance(block, dict):
            continue
        for key, value in block.items():
            token = _norm(value)
            if not _is_blank(token) and key not in merged:
                merged[key] = token
    return merged


def merge_context(*sources: object) -> dict:
    """Gather regime signal fields from arbitrary runtime payloads (setup, market packet).

    Scans each source dict at the top level and under the common nesting keys, keeping the
    first informative value seen for each signal. Tolerant of non-dict inputs (ignored).
    """
    merged: dict[str, str] = {}

    def absorb(block: object) -> None:
        if not isinstance(block, dict):
            return
        for key in _SIGNAL_KEYS:
            if key in merged:
                continue
            token = _norm(block.get(key))
            if not _is_blank(token):
                merged[key] = token

    for source in sources:
        absorb(source)
        if isinstance(source, dict):
            for nest in _NEST_KEYS:
                absorb(source.get(nest))
    return merged


def classify_regime(context: dict) -> RegimeResult:
    """Classify a merged macro-context dict into a coarse risk regime."""
    score = 0.0
    confidence = 0
    signals: dict[str, str] = {}
    reasons: list[str] = []

    for key, scorer in _SCORERS.items():
        token = _norm(context.get(key))
        if _is_blank(token):
            continue
        contribution = scorer(token)
        if contribution == 0.0:
            continue
        score += contribution
        confidence += 1
        signals[key] = token
        direction = "risk-on" if contribution > 0 else "risk-off"
        reasons.append(f"{key}={token} ({direction} {contribution:+g})")

    if confidence == 0:
        return RegimeResult(UNKNOWN, 0.0, 0, signals, ["no informative macro signals"])
    if score >= _DECISION_THRESHOLD:
        regime = RISK_ON
    elif score <= -_DECISION_THRESHOLD:
        regime = RISK_OFF
    else:
        regime = NEUTRAL
    return RegimeResult(regime, score, confidence, signals, reasons)


def classify_trade(trade: dict) -> RegimeResult:
    """Convenience: extract context from a raw ledger trade and classify it."""
    return classify_regime(extract_context(trade))
