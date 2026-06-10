"""Configuration loaded from environment / .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv


def _get_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def _get_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    return int(raw) if raw not in (None, "") else default


def _get_float(name: str, default: float) -> float:
    raw = os.getenv(name)
    return float(raw) if raw not in (None, "") else default


def _get_str(name: str, default: str = "") -> str:
    raw = os.getenv(name)
    return raw if raw not in (None, "") else default


@dataclass(frozen=True)
class Config:
    # Alpaca
    alpaca_api_key: str
    alpaca_secret_key: str
    alpaca_paper: bool
    alpaca_data_feed: str

    # Anthropic
    anthropic_api_key: str
    anthropic_model: str

    # Email
    gmail_address: str
    gmail_app_password: str
    email_to: str

    # Universe / analysis
    universe_exchange: str
    max_universe: int
    portfolio_size: int
    min_price: float
    min_avg_dollar_volume: float
    liquidity_lookback_days: int
    news_lookback_days: int
    max_headlines_per_ticker: int

    # Benchmark
    benchmark_symbol: str
    benchmark_fallback: str

    # Scheduling
    schedule_mode: str
    run_time: str
    run_timezone: str
    loop_interval_seconds: int

    # Behavior
    submit_orders_when_closed: bool
    dry_run: bool
    db_path: str

    @classmethod
    def from_env(cls) -> "Config":
        """Load config, reading a local .env file if present."""
        load_dotenv()

        gmail = _get_str("GMAIL_ADDRESS")
        return cls(
            alpaca_api_key=_get_str("ALPACA_API_KEY"),
            alpaca_secret_key=_get_str("ALPACA_SECRET_KEY"),
            alpaca_paper=_get_bool("ALPACA_PAPER", True),
            alpaca_data_feed=_get_str("ALPACA_DATA_FEED", "iex").lower(),
            anthropic_api_key=_get_str("ANTHROPIC_API_KEY"),
            anthropic_model=_get_str("ANTHROPIC_MODEL", "claude-haiku-4-5"),
            gmail_address=gmail,
            gmail_app_password=_get_str("GMAIL_APP_PASSWORD"),
            email_to=_get_str("EMAIL_TO", gmail),
            universe_exchange=_get_str("UNIVERSE_EXCHANGE", "AMEX"),
            max_universe=_get_int("MAX_UNIVERSE", 40),
            portfolio_size=_get_int("PORTFOLIO_SIZE", 10),
            min_price=_get_float("MIN_PRICE", 1.0),
            min_avg_dollar_volume=_get_float("MIN_AVG_DOLLAR_VOLUME", 1_000_000),
            liquidity_lookback_days=_get_int("LIQUIDITY_LOOKBACK_DAYS", 30),
            news_lookback_days=_get_int("NEWS_LOOKBACK_DAYS", 7),
            max_headlines_per_ticker=_get_int("MAX_HEADLINES_PER_TICKER", 8),
            benchmark_symbol=_get_str("BENCHMARK_SYMBOL", "^XAX"),
            benchmark_fallback=_get_str("BENCHMARK_FALLBACK", "IWM"),
            schedule_mode=_get_str("SCHEDULE_MODE", "daily").lower(),
            run_time=_get_str("RUN_TIME", "09:45"),
            run_timezone=_get_str("RUN_TIMEZONE", "America/New_York"),
            loop_interval_seconds=_get_int("LOOP_INTERVAL_SECONDS", 86400),
            submit_orders_when_closed=_get_bool("SUBMIT_ORDERS_WHEN_CLOSED", True),
            dry_run=_get_bool("DRY_RUN", False),
            db_path=_get_str("DB_PATH", "data/bombastic.db"),
        )

    def validate(self) -> None:
        """Raise a clear error if required secrets are missing."""
        missing = [
            name
            for name, value in (
                ("ALPACA_API_KEY", self.alpaca_api_key),
                ("ALPACA_SECRET_KEY", self.alpaca_secret_key),
                ("ANTHROPIC_API_KEY", self.anthropic_api_key),
                ("GMAIL_ADDRESS", self.gmail_address),
                ("GMAIL_APP_PASSWORD", self.gmail_app_password),
            )
            if not value
        ]
        if missing:
            raise ValueError(
                "Missing required configuration: "
                + ", ".join(missing)
                + ". Copy .env.example to .env and fill it in."
            )
