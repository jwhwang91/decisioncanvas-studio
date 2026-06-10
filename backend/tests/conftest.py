"""Shared test configuration.

Force deterministic, offline market data so the suite never depends on Binance/network.
Real OHLCV fetching is exercised separately; unit tests use the mock generator.
"""
import os

os.environ.setdefault("LIVE_MARKET_DATA", "0")
