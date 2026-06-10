"""Benchmark pricing.

Tries the NYSE American Composite (^XAX) via Yahoo Finance. If that's
unavailable, falls back to a tradeable ETF proxy (default IWM) priced through
Alpaca. Returns the current value; the runner pairs it with a stored inception
baseline to compute a 'since inception' return.
"""

from __future__ import annotations

import logging

from alpaca.data.requests import StockLatestTradeRequest

from .alpaca_client import AlpacaClient
from .config import Config

log = logging.getLogger(__name__)


def get_benchmark_value(client: AlpacaClient, config: Config) -> tuple[str, bool, float | None]:
    """Return (symbol_used, used_fallback, current_value)."""
    value = _yahoo_last_close(config.benchmark_symbol)
    if value is not None:
        return config.benchmark_symbol, False, value

    log.warning(
        "Benchmark %s unavailable via Yahoo; falling back to %s",
        config.benchmark_symbol,
        config.benchmark_fallback,
    )
    value = _alpaca_last_price(client, config.benchmark_fallback)
    return config.benchmark_fallback, True, value


def _yahoo_last_close(symbol: str) -> float | None:
    try:
        import yfinance as yf

        hist = yf.Ticker(symbol).history(period="5d")
        if hist is None or hist.empty:
            return None
        return float(hist["Close"].dropna().iloc[-1])
    except Exception as exc:  # noqa: BLE001 - unofficial source, tolerate failure
        log.warning("Yahoo lookup for %s failed: %s", symbol, exc)
        return None


def _alpaca_last_price(client: AlpacaClient, symbol: str) -> float | None:
    try:
        req = StockLatestTradeRequest(symbol_or_symbols=symbol, feed=client.feed)
        trades = client.data.get_stock_latest_trade(req)
        trade = trades.get(symbol)
        if trade is not None:
            return float(trade.price)
    except Exception as exc:  # noqa: BLE001
        log.warning("Alpaca latest trade for %s failed: %s", symbol, exc)

    # Last resort: most recent daily close.
    bars = client.get_daily_bars([symbol], days=7).get(symbol) or []
    if bars:
        return float(bars[-1].close)
    return None
