"""Paper forward-test harness for the full DecisionCanvas trading stack.

Runs real setups through the *entire* live engine — market data → market-packet (regime triad:
BTC structure + BTC.D + USDT.D + DXY) → veto/size-down gate → paper executor — and records every
decision to a durable, append-only ledger under ``data/logs/forward_test/``. Crucially it also
logs VETOED setups as *shadows*, so the resolver can later answer "was the veto correct?" — the
forward-data answer to the over-defensiveness question.

This never touches ``data/history`` (the real track record); it writes only to ``data/logs``.

Subcommands
-----------
  run      Open paper positions for a watchlist (or proposals dropped in inbox/), live data.
  resolve  Mark open positions won/lost/open by checking subsequent live price vs SL/TP, and
           record each trade's beta-residual (R net of same-direction BTC drift over its window).
  report   Summarise the ledger: decision mix, regime distribution, forward R, shadow R, and the
           beta-residual benchmark -- whether realized R is idiosyncratic edge or just market beta.

Usage (from repo root)
----------------------
  python -m backend.scripts.paper_forward_test run --symbols BTCUSDT ETHUSDT SOLUSDT
  python -m backend.scripts.paper_forward_test resolve
  python -m backend.scripts.paper_forward_test report

Honesty: the watchlist candidates are STRUCTURAL TEST FIXTURES (ATR-based entry/SL/TP) to
exercise the gate + execution mechanics on live structure — they are not an alpha source. In
real operation, drop external GEM A+ proposals as JSON into ``data/logs/forward_test/inbox/``
and they are used instead. Either way the regime gate under test is identical.
"""
from __future__ import annotations

import argparse
import asyncio
import io
import json
import os
import sys
from datetime import UTC, datetime

# Put backend/ on the path so we import the SAME ``app.*`` modules as the rest of the codebase
# (importing via ``backend.app.*`` would create duplicate module instances and double-register
# handlers).
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from app.config import get_settings  # noqa: E402
from app.exchange.market_data import DEFAULT_WINDOW, load_market_candles  # noqa: E402
from app.services.market_packet import atr  # noqa: E402
from app.workflow_engine.runtime import WorkflowRunRequest, run_workflow  # noqa: E402
from app.workflow_engine.templates import load_template  # noqa: E402

LEDGER_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "data", "logs", "forward_test")
POSITIONS = os.path.join(LEDGER_DIR, "positions.jsonl")
INBOX = os.path.join(LEDGER_DIR, "inbox")

DEFAULT_WATCHLIST = ["BTCUSDT", "ETHUSDT", "SOLUSDT", "SUIUSDT", "WLDUSDT", "ARBUSDT"]
DEFAULT_RR = 2.0
DEFAULT_TIMEFRAME = "1h"


# ----------------------------------------------------------------------------- pure cores
def synth_candidate(symbol: str, direction: str, last_close: float, atr_abs: float,
                    *, rr: float = DEFAULT_RR, leverage: int = 5) -> dict:
    """Build a schema-complete structural candidate from live structure (deterministic).

    SL is 1.5x ATR from entry (invalidation-based, not RR-manufactured); TP is ``rr`` x risk.
    """
    direction = direction.upper()
    risk = max(atr_abs * 1.5, last_close * 1e-4)
    if direction == "LONG":
        entry, sl, tp = last_close, last_close - risk, last_close + rr * risk
    else:
        entry, sl, tp = last_close, last_close + risk, last_close - rr * risk
    return {
        "mode": "paper",
        "symbol": symbol,
        "direction": direction,
        "grade": "TEST",
        "entry": round(entry, 8),
        "stop_loss": round(sl, 8),
        "take_profits": [{"price": round(tp, 8), "pct": 100}],
        "rr_ratio": rr,
        "leverage": leverage,
        "invalidation": "structural SL (1.5x ATR)",
        "timeout_condition": "cancel if unfilled by next session",
        "notes": "forward-test structural fixture (not an alpha signal)",
        "source": "forward_test_synthetic",
        "mock_decision": "PASS",  # hold the model gate constant; isolate the regime overlay
    }


def resolve_outcome(direction: str, entry: float, sl: float, tp: float, candles: list[dict]):
    """Walk candles after entry; return (status, r_multiple, exit_price, reason, exit_t).

    ``exit_t`` is the timestamp (ms) of the candle that triggered the exit, or ``None`` while
    still open — it bounds the holding window used by the beta-residual benchmark.
    Conservative: if a single candle spans both SL and TP, the stop is assumed hit first.
    """
    direction = direction.upper()
    risk = abs(entry - sl)
    if risk <= 0:
        return "invalid", 0.0, None, "zero risk", None
    r_win = abs(tp - entry) / risk
    for c in candles:
        hi, lo, t = float(c["h"]), float(c["l"]), c.get("t")
        if direction == "LONG":
            if lo <= sl:
                return "lost", -1.0, sl, "SL hit", t
            if hi >= tp:
                return "won", round(r_win, 3), tp, "TP hit", t
        else:
            if hi >= sl:
                return "lost", -1.0, sl, "SL hit", t
            if lo <= tp:
                return "won", round(r_win, 3), tp, "TP hit", t
    return "open", None, None, "neither SL nor TP touched yet", None


# ----------------------------------------------------------------------------- beta benchmark
BETA_SYMBOL = "BTCUSDT"  # broad-market proxy: is the trade's R just crypto-beta over the window?


def _close_at(candles: list[dict], ms: float):
    """Benchmark close at/just-before ``ms`` (fallback: earliest close if ms precedes data)."""
    before = [c for c in candles if isinstance(c.get("t"), (int, float)) and c["t"] <= ms]
    if before:
        return float(before[-1]["c"])
    return float(candles[0]["c"]) if candles else None


def beta_return(direction: str, bench_candles: list[dict], start_ms: float, end_ms: float):
    """Directional fractional return of the benchmark over [start_ms, end_ms].

    LONG profits when the benchmark rises; SHORT when it falls. ``None`` if uncomputable.
    """
    p0 = _close_at(bench_candles, start_ms)
    p1 = _close_at(bench_candles, end_ms)
    if p0 is None or p1 is None or p0 <= 0:
        return None
    raw = (p1 - p0) / p0
    return raw if direction.upper() == "LONG" else -raw


def beta_residual(direction: str, entry: float, sl: float, trade_r: float,
                  bench_candles: list[dict], start_ms: float, end_ms: float):
    """Return (beta_r, residual_r): trade R minus the R a same-risk benchmark clone earned.

    The benchmark clone takes the *same direction* and the *same risk fraction* (|entry-sl|/entry)
    as the actual trade, expressed in the trade's own R units, so ``residual = trade_r - beta_r``
    is the idiosyncratic (skill/structure) component net of broad-market drift.
    """
    if not entry:
        return None, None
    risk_frac = abs(entry - sl) / entry
    br = beta_return(direction, bench_candles, start_ms, end_ms)
    if br is None or risk_frac <= 0:
        return None, None
    beta_r = br / risk_frac
    return round(beta_r, 3), round(trade_r - beta_r, 3)


def decision_from_events(events) -> dict:
    """Extract the gate outcome + regime read + paper fill from a run's event stream."""
    out: dict = {"statuses": {}, "regime": {}, "gate": {}, "fill": {}}
    for e in events:
        if e.kind in {"node_completed", "node_blocked", "node_skipped", "node_waiting"} and e.node_id:
            out["statuses"][e.node_id] = e.kind
        payload = getattr(e, "payload", None) or {}
        outputs = payload.get("outputs") or {}
        if e.node_id == "market_packet" and e.kind == "node_completed":
            pkt = outputs.get("packet") or {}
            out["regime"] = {"label": pkt.get("regime_label"),
                             "signals": pkt.get("regime_snapshot") or {},
                             "macro": pkt.get("macro") or {}, "btc": pkt.get("btc") or {}}
        if e.node_id == "final_gate" and e.kind == "node_completed":
            dec = outputs.get("decision") or {}
            out["gate"] = {"decision": dec.get("decision"), "regime_action": dec.get("regime_action"),
                           "size_factor": dec.get("regime_size_factor")}
        if e.node_id == "risk_gate" and e.kind == "node_completed" and not out["gate"]:
            dec = outputs.get("decision") or {}
            out["gate"] = {"decision": dec.get("decision"), "regime_action": dec.get("regime_action"),
                           "size_factor": dec.get("regime_size_factor")}
        if e.node_id == "paper_executor" and e.kind == "node_completed":
            order = outputs.get("order") or {}
            out["fill"] = {"size_factor": order.get("size_factor"), "order_id": order.get("order_id")}
    return out


# ----------------------------------------------------------------------------- IO helpers
def _read_ledger() -> list[dict]:
    if not os.path.exists(POSITIONS):
        return []
    with io.open(POSITIONS, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def _append(record: dict) -> None:
    os.makedirs(LEDGER_DIR, exist_ok=True)
    with io.open(POSITIONS, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")


def _rewrite(records: list[dict]) -> None:
    with io.open(POSITIONS, "w", encoding="utf-8") as fh:
        for r in records:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


def _run_engine(setup: dict, settings) -> list:
    req = WorkflowRunRequest(
        workflow=load_template("trading_ict_manual_gate"),
        runtime_inputs={"setup_input": setup},
        auto_approve_paper=True, step_delay_ms=0, agent_mode="mock",
    )

    async def collect():
        return [e async for e in run_workflow(req)]

    return asyncio.run(collect())


def _load_inbox() -> list[dict]:
    if not os.path.isdir(INBOX):
        return []
    proposals = []
    for name in sorted(os.listdir(INBOX)):
        if name.endswith(".json"):
            with io.open(os.path.join(INBOX, name), encoding="utf-8") as fh:
                proposals.append(json.load(fh))
    return proposals


# ----------------------------------------------------------------------------- subcommands
def cmd_run(args) -> None:
    settings = get_settings()
    now = datetime.now(UTC).isoformat()
    proposals = _load_inbox()
    candidates: list[dict] = []

    if proposals:
        candidates = proposals
        print(f"Using {len(proposals)} external proposal(s) from inbox.")
    else:
        symbols = args.symbols or DEFAULT_WATCHLIST
        for symbol in symbols:
            candles, source, _ = load_market_candles(symbol, DEFAULT_TIMEFRAME, DEFAULT_WINDOW, settings)
            if not candles:
                continue
            last = float(candles[-1]["c"])
            a = atr(candles)
            for direction in ("LONG", "SHORT"):
                candidates.append({**synth_candidate(symbol, direction, last, a),
                                   "_source_label": source})

    opened = vetoed = sized = 0
    for setup in candidates:
        events = _run_engine(setup, settings)
        info = decision_from_events(events)
        st = info["statuses"]
        if st.get("paper_executor") == "node_completed":
            status = "open"
            opened += 1
            if (info["fill"].get("size_factor") or 1.0) < 1.0:
                sized += 1
        elif st.get("rejected_log") == "node_completed":
            status = "vetoed_shadow"  # logged so we can later check if the veto was right
            vetoed += 1
        else:
            status = "skipped"
        record = {
            "id": f"ft_{setup.get('symbol')}_{setup.get('direction')}_{now}",
            "opened_at": now, "symbol": setup.get("symbol"), "direction": (setup.get("direction") or "").upper(),
            "entry": setup.get("entry"), "sl": setup.get("stop_loss"),
            "tp": (setup.get("take_profits") or [{}])[0].get("price"),
            "timeframe": DEFAULT_TIMEFRAME, "rr": setup.get("rr_ratio", DEFAULT_RR),
            "regime_label": info["regime"].get("label"), "regime_signals": info["regime"].get("signals"),
            "macro": info["regime"].get("macro"), "btc": info["regime"].get("btc"),
            "gate_decision": info["gate"].get("decision"), "regime_action": info["gate"].get("regime_action"),
            "size_factor": info["fill"].get("size_factor") or info["gate"].get("size_factor") or 1.0,
            "data_source": setup.get("_source_label", "inbox"),
            "status": status, "r_multiple": None, "resolved_at": None, "exit_reason": None,
        }
        _append(record)
        print(f"  {record['symbol']:10} {record['direction']:5} regime={record['regime_label'] or '?':9} "
              f"-> {record['gate_decision'] or '?':10} size x{record['size_factor']} [{status}]")
    print(f"\nRun complete - opened={opened} sized_down={sized} vetoed(shadow)={vetoed} - ledger: {POSITIONS}")


def _iso_to_ms(iso: str) -> float:
    return datetime.fromisoformat(iso).timestamp() * 1000.0


def cmd_resolve(args) -> None:
    settings = get_settings()
    records = _read_ledger()
    now = datetime.now(UTC).isoformat()
    changed = 0
    # Broad-market benchmark candles, fetched once and reused for every beta-residual calc.
    bench_candles, _, _ = load_market_candles(BETA_SYMBOL, DEFAULT_TIMEFRAME, DEFAULT_WINDOW, settings)
    for r in records:
        if r.get("status") not in {"open", "vetoed_shadow"} or r.get("r_multiple") is not None:
            continue
        candles, source, _ = load_market_candles(r["symbol"], r.get("timeframe", DEFAULT_TIMEFRAME),
                                                 DEFAULT_WINDOW, settings)
        # Only candles that STARTED after the position opened are post-entry price action. Without
        # this, resolution would look back over historical bars and fabricate outcomes.
        opened_ms = _iso_to_ms(r["opened_at"])
        future = [c for c in candles if isinstance(c.get("t"), (int, float)) and c["t"] > opened_ms]
        status, rr, exit_price, reason, exit_t = resolve_outcome(
            r["direction"], r["entry"], r["sl"], r["tp"], future)
        if status in {"won", "lost"}:
            r["r_multiple"] = rr
            r["exit_price"] = exit_price
            r["exit_reason"] = reason
            r["resolved_at"] = now
            # Executed positions keep their (won|lost) status; shadows record the counterfactual.
            r["status"] = ("shadow_" + status) if r["status"] == "vetoed_shadow" else status
            # Beta-residual: strip broad-market drift over the actual holding window.
            beta_r, residual_r = beta_residual(
                r["direction"], r["entry"], r["sl"], rr, bench_candles, opened_ms, exit_t or opened_ms)
            if beta_r is not None:
                r["beta_symbol"] = BETA_SYMBOL
                r["beta_r"] = beta_r
                r["residual_r"] = residual_r
            changed += 1
    _rewrite(records)
    print(f"Resolved {changed} position(s). Ledger: {POSITIONS}")


def cmd_report(args) -> None:
    records = _read_ledger()
    if not records:
        print("No forward-test records yet. Run 'run' first.")
        return
    from collections import Counter
    decisions = Counter(r.get("gate_decision") for r in records)
    regimes = Counter(r.get("regime_label") for r in records)

    def realized(filter_fn):
        rs = [r["r_multiple"] * (r.get("size_factor") or 1.0) for r in records
              if filter_fn(r) and isinstance(r.get("r_multiple"), (int, float))]
        return len(rs), round(sum(rs), 2)

    def realized_beta(filter_fn):
        """Size-weighted (trade R, beta R, residual R) over resolved rows carrying a beta read."""
        rows = [r for r in records if filter_fn(r)
                and isinstance(r.get("r_multiple"), (int, float))
                and isinstance(r.get("beta_r"), (int, float))]
        sf = lambda r: (r.get("size_factor") or 1.0)
        trade = sum(sf(r) * r["r_multiple"] for r in rows)
        beta = sum(sf(r) * r["beta_r"] for r in rows)
        return len(rows), round(trade, 2), round(beta, 2), round(trade - beta, 2)

    exec_n, exec_r = realized(lambda r: r["status"] in {"won", "lost"})
    shadow_n, shadow_r = realized(lambda r: str(r["status"]).startswith("shadow_"))
    open_n = sum(1 for r in records if r["status"] in {"open", "vetoed_shadow"})

    print("=" * 70)
    print("PAPER FORWARD-TEST REPORT")
    print("=" * 70)
    print(f"total candidates logged : {len(records)}")
    print(f"gate decisions          : {dict(decisions)}")
    print(f"regime distribution     : {dict(regimes)}")
    print(f"still open / unresolved  : {open_n}")
    print(f"EXECUTED resolved        : n={exec_n}  forward R (size-weighted) = {exec_r:+.2f}")
    print(f"VETOED shadows resolved  : n={shadow_n}  counterfactual R = {shadow_r:+.2f}")
    if shadow_n:
        verdict = ("veto was PROFITABLE protection" if shadow_r < 0
                   else "veto COST opportunity -- gate may be too defensive")
        print(f"  -> vetoed shadows would have netted {shadow_r:+.2f}R: {verdict}")

    # Beta-residual: is the realized R idiosyncratic edge, or just same-direction BTC drift?
    print("-" * 70)
    print(f"BETA-RESIDUAL BENCHMARK (vs same-direction {BETA_SYMBOL} over each holding window)")
    rows = [("EXECUTED", lambda r: r["status"] in {"won", "lost"}),
            ("  - shorts", lambda r: r["status"] in {"won", "lost"} and r["direction"] == "SHORT"),
            ("  - longs", lambda r: r["status"] in {"won", "lost"} and r["direction"] == "LONG"),
            ("VETOED shadows", lambda r: str(r["status"]).startswith("shadow_"))]
    any_beta = False
    for label, filt in rows:
        bn, bt, bb, brsd = realized_beta(filt)
        if bn:
            any_beta = True
            print(f"  {label:16} n={bn:>3}  trade={bt:+6.2f}R  beta={bb:+6.2f}R  residual={brsd:+6.2f}R")
    if any_beta:
        en, et, eb, er = realized_beta(lambda r: r["status"] in {"won", "lost"})
        if en:
            verdict = ("POSITIVE residual edge beyond market beta" if er > 0
                       else "NO edge beyond beta -- realized R is ~just market drift")
            print(f"  -> executed residual {er:+.2f}R over {en} trade(s): {verdict}")
    else:
        print("  (no resolved trades carry a beta read yet -- residual accrues as trades resolve)")
    print("=" * 70)


def main() -> None:
    parser = argparse.ArgumentParser(description="Paper forward-test the DecisionCanvas trading stack.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    p_run = sub.add_parser("run", help="Open paper positions (watchlist or inbox proposals).")
    p_run.add_argument("--symbols", nargs="*", help="Override the watchlist symbols.")
    p_run.set_defaults(func=cmd_run)
    sub.add_parser("resolve", help="Resolve open positions vs live price.").set_defaults(func=cmd_resolve)
    sub.add_parser("report", help="Summarise the forward-test ledger.").set_defaults(func=cmd_report)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
