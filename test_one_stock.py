"""Step 1 sanity check: can we reach Alpaca for ONE stock + its news?

Run:  .\.venv\Scripts\python.exe test_one_stock.py [SYMBOL]
"""

from __future__ import annotations

import sys

from bombastic_bot.alpaca_client import AlpacaClient
from bombastic_bot.config import Config


def main() -> None:
    symbol = (sys.argv[1] if len(sys.argv) > 1 else "AAPL").upper()

    print(f"=== Bombastic step-1 check for {symbol} ===\n")

    config = Config.from_env()
    print(f"Alpaca key present : {bool(config.alpaca_api_key)}")
    print(f"Alpaca paper mode  : {config.alpaca_paper}")
    print(f"Data feed          : {config.alpaca_data_feed}\n")

    client = AlpacaClient(config)

    # --- Account (proves auth works) ----------------------------------------
    print("[1] Account / auth check...")
    acct = client.get_account()
    print(f"    OK - account status={acct.status}, "
          f"cash=${acct.cash}, equity=${acct.equity}\n")

    # --- Latest daily bar (price) -------------------------------------------
    print("[2] Daily bars (price)...")
    bars = client.get_daily_bars([symbol], days=10)
    sym_bars = bars.get(symbol, [])
    if sym_bars:
        last = sym_bars[-1]
        print(f"    OK - {len(sym_bars)} bars. "
              f"Latest close=${last.close} on {last.timestamp.date()}\n")
    else:
        print("    WARNING - no bars returned (feed/plan issue?)\n")

    # --- News ----------------------------------------------------------------
    print("[3] Related news...")
    news = client.get_news([symbol], lookback_days=14, per_symbol=5)
    headlines = news.get(symbol, [])
    if not headlines:
        print("    WARNING - no headlines returned for this symbol.\n")
    else:
        print(f"    OK - {len(headlines)} headlines:\n")
        for i, h in enumerate(headlines, 1):
            print(f"    {i}. {h.headline}")
            print(f"       ({h.source} @ {h.created_at})")
            if h.summary:
                print(f"       {h.summary[:160]}")
            print()

    print("=== Done ===")


if __name__ == "__main__":
    main()
