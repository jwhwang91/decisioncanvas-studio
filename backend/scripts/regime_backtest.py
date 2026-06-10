"""Three-way backtest over the closed-trade ledger.

Compares, on the *same* 119-trade history:

  1. BASELINE          - every trade as it was actually taken.
  2. GLOBAL_LONG_BAN   - reject all LONGs outright (the blunt fix).
  3. REGIME_CONDITIONAL - condition LONGs on the deterministic regime classifier:
        SHORT            -> full size (shorts are +EV across regimes here)
        LONG / RISK_ON   -> full size
        LONG / NEUTRAL   -> full size
        LONG / UNKNOWN   -> SIZE_DOWN (0.5x) - stay in, smaller, keep collecting labels
        LONG / RISK_OFF  -> HARD_VETO (skip) - alt longs into dollar-bid / stable-flight

The regime->action policy is fixed a priori from mechanism (not fitted to outcomes); the
classifier reads only pre-trade macro context. This is in-sample validation on a small
sample, so treat it as explanatory, not as out-of-sample proof.

Run:  python -m backend.scripts.regime_backtest        (from repo root)
      python backend/scripts/regime_backtest.py
"""
from __future__ import annotations

import io
import json
import os
import sys
from collections import defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))
from backend.app.services.regime_classifier import classify_trade  # noqa: E402

HISTORY = os.path.join(
    os.path.dirname(__file__), "..", "..", "data", "history", "raw",
    "_02_ICT_Trading_History.json",
)
SIZE_DOWN_FACTOR = 0.5


def r_of(trade: dict):
    r = trade.get("r_multiple")
    return float(r) if isinstance(r, (int, float)) else None


def summarize(name: str, contributions: list[tuple[float, float]]):
    """contributions = list of (effective_R, size) for trades actually taken."""
    if not contributions:
        return {"policy": name, "n": 0, "total_r": 0.0}
    eff = [c[0] for c in contributions]
    total = sum(eff)
    wins = [r for r in eff if r > 0]
    losses = [r for r in eff if r <= 0]
    n = len(eff)
    return {
        "policy": name,
        "n": n,
        "total_r": round(total, 2),
        "avg_r": round(total / n, 3),
        "win_rate": round(len(wins) / n * 100, 1),
        "avg_win": round(sum(wins) / len(wins), 2) if wins else None,
        "avg_loss": round(sum(losses) / len(losses), 2) if losses else None,
        "sized_down": sum(1 for _, s in contributions if s < 1.0),
    }


def run():
    trades = json.load(io.open(HISTORY, encoding="utf-8"))["trade_log"]

    baseline, longban, regime = [], [], []
    regime_long_breakdown = defaultdict(lambda: {"n": 0, "r": 0.0})
    classified = defaultdict(int)

    for t in trades:
        r = r_of(t)
        if r is None:
            continue
        direction = (t.get("direction") or "UNKNOWN").upper()
        reg = classify_trade(t).regime
        classified[reg] += 1

        # 1. BASELINE
        baseline.append((r, 1.0))

        # 2. GLOBAL_LONG_BAN
        if direction != "LONG":
            longban.append((r, 1.0))

        # 3. REGIME_CONDITIONAL
        if direction == "SHORT" or direction == "UNKNOWN":
            regime.append((r, 1.0))
        else:  # LONG
            if reg == "RISK_OFF":
                pass  # HARD_VETO -> not taken
            elif reg == "UNKNOWN":
                regime.append((r * SIZE_DOWN_FACTOR, SIZE_DOWN_FACTOR))
                regime_long_breakdown["UNKNOWN (size-down)"]["n"] += 1
                regime_long_breakdown["UNKNOWN (size-down)"]["r"] += r * SIZE_DOWN_FACTOR
            else:  # RISK_ON or NEUTRAL -> full size
                regime.append((r, 1.0))
                regime_long_breakdown[f"{reg} (full)"]["n"] += 1
                regime_long_breakdown[f"{reg} (full)"]["r"] += r
            if reg == "RISK_OFF":
                regime_long_breakdown["RISK_OFF (vetoed)"]["n"] += 1
                regime_long_breakdown["RISK_OFF (vetoed)"]["r"] += 0.0

    results = [
        summarize("1. BASELINE (current)", baseline),
        summarize("2. GLOBAL_LONG_BAN", longban),
        summarize("3. REGIME_CONDITIONAL", regime),
    ]

    print("=" * 78)
    print("THREE-WAY BACKTEST  (data/history/raw/_02_ICT_Trading_History.json)")
    print("=" * 78)
    hdr = f"{'policy':26}{'trades':>7}{'totR':>9}{'avgR':>8}{'WR%':>7}{'avgW':>7}{'avgL':>7}"
    print(hdr)
    print("-" * 78)
    for s in results:
        print(f"{s['policy']:26}{s['n']:>7}{s['total_r']:>9}"
              f"{s.get('avg_r',''):>8}{s.get('win_rate',''):>7}"
              f"{s.get('avg_win',''):>7}{s.get('avg_loss',''):>7}")
    print("-" * 78)
    print(f"size-down trades in policy 3: {results[2].get('sized_down')}")
    print(f"\nregime classification of all scored trades: {dict(classified)}")
    print("\nLONG handling under REGIME_CONDITIONAL:")
    for k in sorted(regime_long_breakdown):
        v = regime_long_breakdown[k]
        print(f"  {k:24} n={v['n']:>3}  R contributed={round(v['r'],2):>7}")
    return results


if __name__ == "__main__":
    run()
