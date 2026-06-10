"""Trading logic: startup seeding and the daily one-in / one-out swap.

- Startup (account holds nothing): buy the top PORTFOLIO_SIZE tickers by score,
  equal-weight by available cash, fractional notional market orders.
- Daily (account already holds positions): sell the lowest-bombastic-scoring
  current holding, then buy the highest-scoring ticker not already held.

Idempotent: if positions already exist, we never re-seed — we just swap.
"""

from __future__ import annotations

import logging

from alpaca.trading.enums import OrderSide

from .alpaca_client import AlpacaClient
from .config import Config
from .models import OrderExecution, ScoredTicker

log = logging.getLogger(__name__)


def run_trades(
    client: AlpacaClient,
    config: Config,
    scored: list[ScoredTicker],
) -> list[OrderExecution]:
    if config.dry_run:
        log.info("DRY_RUN enabled — skipping all order submission")
        return []
    if not scored:
        log.info("No scored tickers — nothing to trade")
        return []

    positions = client.get_positions()
    held = {p.symbol for p in positions}

    if not held:
        return _seed_portfolio(client, config, scored)
    return _swap_one(client, config, scored, positions)


def _seed_portfolio(
    client: AlpacaClient, config: Config, scored: list[ScoredTicker]
) -> list[OrderExecution]:
    ranked = sorted(scored, key=lambda s: s.score.bombastic_score, reverse=True)
    picks = ranked[: config.portfolio_size]
    if not picks:
        return []

    account = client.get_account()
    buying_power = float(account.cash)
    # Leave a small buffer so rounding never exceeds available cash.
    per_position = (buying_power * 0.98) / len(picks)
    log.info(
        "Seeding portfolio: %d positions at ~$%.2f each", len(picks), per_position
    )

    executions: list[OrderExecution] = []
    for st in picks:
        executions.append(
            _buy(client, st.symbol, per_position, reason="startup buy", score=st.score.bombastic_score)
        )
    return executions


def _swap_one(
    client: AlpacaClient,
    config: Config,
    scored: list[ScoredTicker],
    positions: list,
) -> list[OrderExecution]:
    score_by_symbol = {st.symbol: st.score.bombastic_score for st in scored}
    held = {p.symbol for p in positions}

    # --- Pick the loser to sell: lowest-scoring current holding. ---
    # Holdings without a score this run are treated as score -1 (most stale).
    def holding_score(symbol: str) -> int:
        return score_by_symbol.get(symbol, -1)

    sell_symbol = min(held, key=holding_score)
    sell_position = next(p for p in positions if p.symbol == sell_symbol)
    sell_value = float(sell_position.market_value)

    # --- Pick the winner to buy: highest-scoring ticker not held. ---
    candidates = [st for st in scored if st.symbol not in held]
    if not candidates:
        log.info("No un-held scored tickers to buy — skipping swap")
        return []
    buy = max(candidates, key=lambda s: s.score.bombastic_score)

    log.info(
        "Swap: SELL %s (score %s) -> BUY %s (score %s)",
        sell_symbol,
        holding_score(sell_symbol),
        buy.symbol,
        buy.score.bombastic_score,
    )

    executions: list[OrderExecution] = []
    executions.append(
        _sell(client, sell_symbol, reason=f"swap out (lowest score {holding_score(sell_symbol)})")
    )
    # Reinvest roughly the proceeds of the sale into the new pick.
    executions.append(
        _buy(client, buy.symbol, sell_value, reason="swap in (highest un-held score)", score=buy.score.bombastic_score)
    )
    return executions


def _buy(
    client: AlpacaClient, symbol: str, notional: float, reason: str, score: int | None = None
) -> OrderExecution:
    note = reason if score is None else f"{reason} (score {score})"
    try:
        order = client.submit_market_notional(symbol, notional, OrderSide.BUY)
        return OrderExecution(
            symbol=symbol,
            side="buy",
            notional=round(notional, 2),
            qty=_safe_float(getattr(order, "qty", None)),
            status=str(getattr(order, "status", "submitted")),
            order_id=str(getattr(order, "id", "")),
            reason=note,
        )
    except Exception as exc:  # noqa: BLE001
        log.error("Buy %s failed: %s", symbol, exc)
        return OrderExecution(symbol, "buy", round(notional, 2), None, "error", reason=note, error=str(exc))


def _sell(client: AlpacaClient, symbol: str, reason: str) -> OrderExecution:
    try:
        order = client.close_position(symbol)
        return OrderExecution(
            symbol=symbol,
            side="sell",
            notional=None,
            qty=_safe_float(getattr(order, "qty", None)),
            status=str(getattr(order, "status", "submitted")),
            order_id=str(getattr(order, "id", "")),
            reason=reason,
        )
    except Exception as exc:  # noqa: BLE001
        log.error("Sell %s failed: %s", symbol, exc)
        return OrderExecution(symbol, "sell", None, None, "error", reason=reason, error=str(exc))


def _safe_float(value):
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None
