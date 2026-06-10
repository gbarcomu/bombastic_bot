# 💥 Bombastic Bot

A **for-fun meme trading bot** for the NYSE American exchange. It is **not** for
making money — it's a toy. An LLM rates the "Bombasticness" of stocks based
*only* on their news, and the bot trades on those vibes via **Alpaca paper
trading**.

> Paper trading. Not financial advice. The "Bombastic score" is one LLM's
> entirely subjective interpretation of news headlines.

## What it does, each run

1. Pulls active **NYSE American (AMEX)** assets from Alpaca and filters them to a
   universe of up to `MAX_UNIVERSE` tickers: a **liquidity floor** (min price +
   min average daily dollar volume) **AND** having **recent news**.
2. Sends every ticker + its headlines to **Claude (Haiku)** in a **single batched
   call**. Claude invents its own definition of "Bombastic" (it is told not to
   ask for clarification) and returns a **0–100 score** + **exactly 2 supporting
   bullet points** per ticker.
3. **Report 1:** ticker, price, price change, bombastic score, 2 bullets.
4. **Trades** (market orders):
   - **Startup** (account empty): buy the top `PORTFOLIO_SIZE` (default 10) by
     score, equal-weight, fractional notional.
   - **Daily** (already holding): sell the lowest-scoring holding, buy the
     highest-scoring ticker not already held.
   - Idempotent — if positions already exist, it never re-seeds; it just swaps.
5. **Report 2:** portfolio value + return vs a benchmark (NYSE American Composite
   `^XAX` via Yahoo, falling back to the `IWM` ETF priced through Alpaca).
6. **Emails** both reports + all order executions (HTML + plaintext) via Gmail.
7. Persists scores / orders / runs to **SQLite** (`DB_PATH`) for an audit trail.

## Project layout

```
src/bombastic_bot/
  __main__.py      # CLI entry point (--once / scheduled)
  config.py        # env/.env configuration
  models.py        # dataclasses passed between modules
  alpaca_client.py # trading + market data + news
  universe.py      # filter NYSE American -> top-N candidates
  scoring.py       # batched Claude "Bombasticness" scoring
  trader.py        # startup seed + daily one-in/one-out swap
  benchmark.py     # ^XAX via Yahoo, IWM fallback via Alpaca
  reports.py       # HTML + plaintext report rendering
  emailer.py       # Gmail SMTP
  storage.py       # SQLite persistence + inception baselines
  runner.py        # orchestrates one full run
  scheduler.py     # daily-at-time / fixed-interval loop
```

## Setup

### 1. Python + dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
```

### 2. Credentials — copy `.env.example` to `.env` and fill in

```powershell
Copy-Item .env.example .env
```

- **Alpaca (paper):** at <https://app.alpaca.markets/> switch to *Paper Trading*,
  then generate API keys → `ALPACA_API_KEY`, `ALPACA_SECRET_KEY`. Keep
  `ALPACA_PAPER=true`.
- **Anthropic:** create a key at <https://console.anthropic.com/> →
  `ANTHROPIC_API_KEY`. (Model defaults to `claude-haiku-4-5`.)
- **Gmail App Password:** you must have **2-Step Verification** enabled, then go
  to <https://myaccount.google.com/apppasswords>, create a 16-character app
  password, and put it in `GMAIL_APP_PASSWORD` (with `GMAIL_ADDRESS`). A normal
  account password will **not** work for SMTP.

### 3. Run

```powershell
# One cycle then exit — best for first test and for cron
python -m bombastic_bot --once --verbose

# Run on the configured schedule (daily at RUN_TIME, default 09:45 ET)
python -m bombastic_bot
```

## Local testing tips

- Set `DRY_RUN=true` to do the full analysis + email **without placing any
  orders**.
- Set `SCHEDULE_MODE=interval` and a small `LOOP_INTERVAL_SECONDS` (e.g. `300`)
  to loop quickly. Lower `MAX_UNIVERSE` (e.g. `10`) to keep each run cheap —
  each run costs roughly **$0.03–0.05** in Claude tokens.
- The market can be closed during testing; with `SUBMIT_ORDERS_WHEN_CLOSED=true`
  (default) Alpaca queues market orders for the next open.

## Cost

Only the Anthropic API costs anything; Alpaca paper, Alpaca News, Gmail, and
Oracle Cloud Free Tier are all free. At Haiku pricing ($1/1M in, $5/1M out) a
batched run over ~40 tickers is roughly **$0.03–0.05**, i.e. **~$1–1.50/month**
on a daily schedule.

## Deploying to Oracle Cloud Free Tier

1. Create an **Always Free** Ampere/A1 (or VM.Standard.E2.1.Micro) instance with
   Ubuntu and SSH in.
2. Install Python and the app:
   ```bash
   sudo apt update && sudo apt install -y python3-venv git
   git clone <your-repo> bombastic-bot && cd bombastic-bot
   python3 -m venv .venv && . .venv/bin/activate
   pip install -e .
   cp .env.example .env && nano .env   # fill in secrets
   ```
3. Keep it running with **systemd** (scheduled mode). Create
   `/etc/systemd/system/bombastic-bot.service`:
   ```ini
   [Unit]
   Description=Bombastic Bot
   After=network-online.target

   [Service]
   Type=simple
   WorkingDirectory=/home/ubuntu/bombastic-bot
   ExecStart=/home/ubuntu/bombastic-bot/.venv/bin/python -m bombastic_bot
   Restart=on-failure
   RestartSec=30

   [Install]
   WantedBy=multi-user.target
   ```
   ```bash
   sudo systemctl daemon-reload
   sudo systemctl enable --now bombastic-bot
   journalctl -u bombastic-bot -f   # watch logs
   ```
   *Alternative:* set `SCHEDULE_MODE` aside and use system `cron` to call
   `python -m bombastic_bot --once` daily instead of the long-lived process.

## Notes & limitations

- The daily swap reinvests roughly the **proceeds of the sale** into the new
  pick; because market orders settle asynchronously, sizing is approximate (fine
  for a paper meme bot).
- `^XAX` comes from an unofficial Yahoo endpoint; if it's down the report
  automatically uses the `IWM` proxy and labels it as a fallback.
- "Since inception" returns are anchored to the first run's portfolio equity and
  benchmark price, stored in the `baselines` table.
