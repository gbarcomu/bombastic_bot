"""Step 2 sanity check: can we actually PLACE an order on Alpaca paper?

Places ONE small fractional market BUY (default $10 of AAPL), then prints the
order status, open orders, and positions so you can confirm it landed.

Run:
    .\.venv\Scripts\python.exe test_place_order.py                # $10 AAPL
    .\.venv\Scripts\python.exe test_place_order.py TSLA 25        # $25 TSLA
"""

from __future__ import annotations

import sys

from alpaca.trading.enums import OrderSide

from bombastic_bot.alpaca_client import AlpacaClient
from bombastic_bot.config import Config


def main() -> None:
    symbol = (sys.argv[1] if len(sys.argv) > 1 else "AAPL").upper()
    notional = float(sys.argv[2]) if len(sys.argv) > 2 else 10.0

    print(f"=== Bombastic step-2: place a ${notional:.2f} BUY of {symbol} ===\n")

    config = Config.from_env()
    if not config.alpaca_paper:
        print("REFUSING: ALPACA_PAPER is not true. This test only runs on paper.")
        sys.exit(1)

    client = AlpacaClient(config)

    # --- Account + market clock ---------------------------------------------
    acct = client.get_account()
    print(f"[account] status={acct.status}, cash=${acct.cash}, "
          f"buying_power=${acct.buying_power}")

    try:
        is_open = client.is_market_open()
    except Exception as exc:  # noqa: BLE001
        is_open = None
        print(f"[clock] could not read market clock: {exc}")
    print(f"[clock] market open? {is_open}")
    if is_open is False:
        print("        (closed -> a market order will QUEUE for the next open "
              "if SUBMIT_ORDERS_WHEN_CLOSED=true)\n")
    else:
        print()

    # --- Submit the order ----------------------------------------------------
    print(f"[order] submitting market BUY notional=${notional:.2f} {symbol} ...")
    try:
        order = client.submit_market_notional(symbol, notional, OrderSide.BUY)
    except Exception as exc:  # noqa: BLE001
        print(f"        FAILED: {type(exc).__name__}: {exc}")
        sys.exit(1)

    print("        OK - order accepted:")
    print(f"          id     : {getattr(order, 'id', '')}")
    print(f"          symbol : {getattr(order, 'symbol', '')}")
    print(f"          side   : {getattr(order, 'side', '')}")
    print(f"          notional: {getattr(order, 'notional', '')}")
    print(f"          qty    : {getattr(order, 'qty', '')}")
    print(f"          status : {getattr(order, 'status', '')}")
    print(f"          submitted_at: {getattr(order, 'submitted_at', '')}\n")

    # --- Positions after -----------------------------------------------------
    print("[positions] current holdings:")
    positions = client.get_positions()
    if not positions:
        print("          (none yet — a queued order shows up only after it fills)")
    for p in positions:
        print(f"          {p.symbol}: qty={p.qty}, mkt_value=${p.market_value}")

    print("\n=== Done ===")


if __name__ == "__main__":
    main()
