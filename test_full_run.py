"""Full test run, step by step:

  1. CLEAN  - cancel all open orders + liquidate all positions (blank slate).
  2. ORDERS - run the real pipeline: build universe -> score -> seed portfolio.
  3. REPORT - build the bombastic report and email it.

Steps 2 and 3 are just the bot's own `run_once`, which (on an empty account)
seeds the portfolio, then builds and sends the email. This script only adds the
CLEAN step in front so the test starts from a known-empty state.

Run:
    .\.venv\Scripts\python.exe test_full_run.py
"""

from __future__ import annotations

import logging

from bombastic_bot.alpaca_client import AlpacaClient
from bombastic_bot.config import Config
from bombastic_bot.runner import run_once


def clean_account(client: AlpacaClient) -> None:
    """Cancel every open order and liquidate every position."""
    print("[1] CLEAN — cancelling open orders and closing positions...")

    # Cancel all open orders first so nothing re-fills while we liquidate.
    try:
        cancelled = client.trading.cancel_orders()
        print(f"    cancel_orders -> {len(cancelled or [])} order(s) cancelled")
    except Exception as exc:  # noqa: BLE001
        print(f"    cancel_orders FAILED: {exc}")

    # Liquidate all positions (also cancels related open orders).
    positions = client.get_positions()
    if not positions:
        print("    no open positions to close")
    else:
        print(f"    closing {len(positions)} position(s): "
              + ", ".join(p.symbol for p in positions))
        try:
            client.trading.close_all_positions(cancel_orders=True)
            print("    close_all_positions submitted")
        except Exception as exc:  # noqa: BLE001
            print(f"    close_all_positions FAILED: {exc}")

    # Report resulting state.
    remaining_pos = client.get_positions()
    print(f"    -> positions now: {len(remaining_pos)} "
          "(sell orders queue if the market is closed)\n")


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    config = Config.from_env()
    config.validate()
    if not config.alpaca_paper:
        raise SystemExit("REFUSING: ALPACA_PAPER must be true for this test.")
    if config.dry_run:
        raise SystemExit("DRY_RUN=true would skip order placement; set it false.")

    client = AlpacaClient(config)

    acct = client.get_account()
    print(f"\n=== Bombastic full test run ===")
    print(f"account status={acct.status}, cash=${acct.cash}, "
          f"equity=${acct.equity}\n")

    # Step 1: clean slate.
    clean_account(client)

    # Steps 2 + 3: the real pipeline — seed orders, build report, send email.
    print("[2+3] ORDERS + REPORT — running the real pipeline (run_once)...\n")
    run_once(config)

    print("\n=== Done. Check your inbox for the bombastic report. ===")


if __name__ == "__main__":
    main()
