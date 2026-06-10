"""Build the analysis universe: filter NYSE American assets down to a top-N set.

Filter = (liquidity floor: min price AND min avg dollar volume)
         AND (has at least one news article in the lookback window),
then cap at MAX_UNIVERSE by descending dollar volume.
"""

from __future__ import annotations

import logging

from .alpaca_client import AlpacaClient
from .config import Config
from .models import Candidate

log = logging.getLogger(__name__)


def build_universe(client: AlpacaClient, config: Config) -> list[Candidate]:
    assets = client.list_tradable_assets(config.universe_exchange)
    log.info("Found %d tradable/fractionable %s assets", len(assets), config.universe_exchange)
    if not assets:
        return []

    names = {a.symbol: a.name for a in assets}
    symbols = list(names.keys())

    # 1) Liquidity filter from daily bars.
    bars = client.get_daily_bars(symbols, config.liquidity_lookback_days)
    liquid: list[Candidate] = []
    for sym in symbols:
        sym_bars = bars.get(sym) or []
        if len(sym_bars) < 2:
            continue
        last = sym_bars[-1]
        prev = sym_bars[-2]
        price = float(last.close)
        avg_dollar_vol = sum(float(b.close) * float(b.volume) for b in sym_bars) / len(sym_bars)
        if price < config.min_price or avg_dollar_vol < config.min_avg_dollar_volume:
            continue
        liquid.append(
            Candidate(
                symbol=sym,
                name=names.get(sym, ""),
                price=price,
                prev_close=float(prev.close),
                avg_dollar_volume=avg_dollar_vol,
            )
        )
    log.info("%d assets passed the liquidity floor", len(liquid))
    if not liquid:
        return []

    # Prioritise by dollar volume before the (rate-limited) news lookups.
    liquid.sort(key=lambda c: c.avg_dollar_volume or 0.0, reverse=True)

    # 2) News filter — attach headlines, keep only those with recent news.
    news = client.get_news(
        [c.symbol for c in liquid],
        lookback_days=config.news_lookback_days,
        per_symbol=config.max_headlines_per_ticker,
    )
    with_news: list[Candidate] = []
    for cand in liquid:
        cand.headlines = news.get(cand.symbol, [])
        if cand.headlines:
            with_news.append(cand)
    log.info("%d assets have recent news", len(with_news))

    # 3) Cap at MAX_UNIVERSE (already sorted by dollar volume).
    universe = with_news[: config.max_universe]
    log.info("Universe capped to %d tickers", len(universe))
    return universe
