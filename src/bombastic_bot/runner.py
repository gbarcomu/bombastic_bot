"""Orchestrate a single end-to-end run."""

from __future__ import annotations

import logging

from . import benchmark as benchmark_mod
from . import reports, scoring
from .alpaca_client import AlpacaClient
from .config import Config
from .emailer import send_report
from .models import BenchmarkResult, ScoredTicker
from .storage import Storage
from .trader import run_trades
from .universe import build_universe

log = logging.getLogger(__name__)


def run_once(config: Config) -> None:
    client = AlpacaClient(config)
    storage = Storage(config.db_path)
    try:
        kind = "startup" if not client.held_symbols() else "daily"
        log.info("Starting %s run", kind)

        if not config.submit_orders_when_closed and not client.is_market_open():
            log.info("Market closed and SUBMIT_ORDERS_WHEN_CLOSED=false — analysis only, no orders")

        # 1) Universe -> 2) batch score -> join.
        candidates = build_universe(client, config)
        scores = scoring.score_candidates(candidates, config)
        score_by_symbol = {s.symbol: s for s in scores}
        scored = [
            ScoredTicker(candidate=c, score=score_by_symbol[c.symbol])
            for c in candidates
            if c.symbol in score_by_symbol
        ]

        # 3) Trade (unless market-closed gating or dry-run blocks it).
        allow_orders = config.submit_orders_when_closed or client.is_market_open()
        orders = run_trades(client, config, scored) if allow_orders else []

        # 4) Portfolio value + return since inception.
        account = client.get_account()
        portfolio_value = _safe_float(getattr(account, "equity", None))
        portfolio_baseline = storage.get_or_set_baseline("portfolio_equity", portfolio_value)
        portfolio_return = _return_pct(portfolio_baseline, portfolio_value)

        # 5) Benchmark value + return since inception.
        bench = _build_benchmark(client, config, storage)

        # 6) Persist.
        storage.record_run(kind, scored, orders, portfolio_value, bench)

        # 7) Email.
        subject, html_body, text_body = reports.build_email(
            kind, scored, orders, portfolio_value, portfolio_return, bench
        )
        send_report(config, subject, html_body, text_body)
        log.info("%s run complete", kind)
    finally:
        storage.close()


def _build_benchmark(client: AlpacaClient, config: Config, storage: Storage) -> BenchmarkResult:
    symbol, used_fallback, current = benchmark_mod.get_benchmark_value(client, config)
    baseline = storage.get_or_set_baseline(f"benchmark::{symbol}", current)
    return BenchmarkResult(
        symbol=symbol,
        used_fallback=used_fallback,
        start_value=baseline,
        current_value=current,
    )


def _return_pct(baseline: float | None, current: float | None) -> float | None:
    if baseline in (None, 0) or current is None:
        return None
    return (current - baseline) / baseline * 100.0


def _safe_float(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None
