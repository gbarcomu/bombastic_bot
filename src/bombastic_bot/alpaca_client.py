"""Thin wrapper over Alpaca's trading, market-data, and news APIs."""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from alpaca.data.enums import DataFeed
from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.historical.news import NewsClient
from alpaca.data.requests import NewsRequest, StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.trading.client import TradingClient
from alpaca.trading.enums import AssetStatus, OrderSide, TimeInForce
from alpaca.trading.requests import GetAssetsRequest, MarketOrderRequest

from .config import Config
from .models import Headline

log = logging.getLogger(__name__)


class AlpacaClient:
    def __init__(self, config: Config):
        self.config = config
        self.trading = TradingClient(
            config.alpaca_api_key,
            config.alpaca_secret_key,
            paper=config.alpaca_paper,
        )
        self.data = StockHistoricalDataClient(
            config.alpaca_api_key, config.alpaca_secret_key
        )
        self.news = NewsClient(config.alpaca_api_key, config.alpaca_secret_key)
        # Free Alpaca keys can only read the IEX feed; SIP requires a paid
        # subscription and otherwise raises on every market-data request.
        self.feed = DataFeed.SIP if config.alpaca_data_feed == "sip" else DataFeed.IEX

    # --- Account / clock -----------------------------------------------------

    def get_account(self):
        return self.trading.get_account()

    def is_market_open(self) -> bool:
        return bool(self.trading.get_clock().is_open)

    # --- Universe ------------------------------------------------------------

    def list_tradable_assets(self, exchange: str) -> list:
        """Active, tradable, fractionable assets on the given exchange."""
        req = GetAssetsRequest(status=AssetStatus.ACTIVE)
        assets = self.trading.get_all_assets(req)
        wanted = exchange.upper()
        return [
            a
            for a in assets
            if str(getattr(a.exchange, "value", a.exchange)).upper() == wanted
            and a.tradable
            and a.fractionable  # required for notional fractional orders
        ]

    # --- Market data ---------------------------------------------------------

    def get_daily_bars(self, symbols: list[str], days: int) -> dict[str, list]:
        """Return {symbol: [bars...]} of daily bars for the last `days` days."""
        if not symbols:
            return {}
        start = datetime.now(timezone.utc) - timedelta(days=days)
        out: dict[str, list] = {}
        failures = 0
        chunks = list(_chunks(symbols, 200))
        # Chunk to keep request sizes sane for large universes.
        for i, chunk in enumerate(chunks, 1):
            log.debug("Fetching daily bars (feed=%s) chunk %d/%d (%d symbols)",
                      self.feed.value, i, len(chunks), len(chunk))
            req = StockBarsRequest(
                symbol_or_symbols=chunk,
                timeframe=TimeFrame.Day,
                start=start,
                feed=self.feed,
            )
            try:
                barset = self.data.get_stock_bars(req)
            except Exception as exc:  # noqa: BLE001 - tolerate data gaps
                failures += 1
                log.warning("Bar request failed (feed=%s): %s", self.feed.value, exc)
                continue
            data = getattr(barset, "data", {}) or {}
            for sym, bars in data.items():
                out[sym] = list(bars)
        if not out:
            log.error(
                "No daily bars returned (feed=%s, %d/%d chunks failed). "
                "If you're on a free Alpaca plan, ensure ALPACA_DATA_FEED=iex.",
                self.feed.value, failures, len(chunks),
            )
        return out

    # --- News ----------------------------------------------------------------

    def get_news(self, symbols: list[str], lookback_days: int, per_symbol: int) -> dict[str, list[Headline]]:
        """Return {symbol: [Headline...]} for recent news per symbol."""
        if not symbols:
            return {}
        start = datetime.now(timezone.utc) - timedelta(days=lookback_days)
        result: dict[str, list[Headline]] = {sym: [] for sym in symbols}

        for chunk in _chunks(symbols, 50):
            req = NewsRequest(
                symbols=",".join(chunk),
                start=start,
                include_content=False,
                limit=50,
            )
            try:
                resp = self.news.get_news(req)
            except Exception as exc:  # noqa: BLE001
                log.warning("News request failed for a chunk: %s", exc)
                continue
            # NewsSet stores parsed articles under .data["news"], not .news.
            articles = getattr(resp, "data", {}).get("news", []) if not isinstance(resp, dict) else resp.get("news", [])
            for article in articles or []:
                headline = Headline(
                    headline=getattr(article, "headline", "") or "",
                    summary=getattr(article, "summary", "") or "",
                    created_at=str(getattr(article, "created_at", "")),
                    source=getattr(article, "source", "") or "",
                )
                for sym in getattr(article, "symbols", []) or []:
                    if sym in result and len(result[sym]) < per_symbol:
                        result[sym].append(headline)
        return result

    # --- Positions / orders --------------------------------------------------

    def get_positions(self) -> list:
        return self.trading.get_all_positions()

    def held_symbols(self) -> set[str]:
        return {p.symbol for p in self.get_positions()}

    def submit_market_notional(self, symbol: str, notional: float, side: OrderSide):
        order = MarketOrderRequest(
            symbol=symbol,
            notional=round(notional, 2),
            side=side,
            time_in_force=TimeInForce.DAY,
        )
        return self.trading.submit_order(order)

    def close_position(self, symbol: str):
        return self.trading.close_position(symbol)


def _chunks(items: list, size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]
