"""SQLite persistence: run history, scores, orders, and inception baselines."""

from __future__ import annotations

import json
import logging
import os
import sqlite3
from datetime import datetime, timezone

from .models import BenchmarkResult, OrderExecution, ScoredTicker

log = logging.getLogger(__name__)


class Storage:
    def __init__(self, db_path: str):
        self.db_path = db_path
        directory = os.path.dirname(db_path)
        if directory:
            os.makedirs(directory, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_at TEXT NOT NULL,
                kind TEXT NOT NULL,
                portfolio_value REAL,
                benchmark_symbol TEXT,
                benchmark_value REAL
            );
            CREATE TABLE IF NOT EXISTS scores (
                run_id INTEGER NOT NULL,
                symbol TEXT NOT NULL,
                price REAL,
                price_change_pct REAL,
                bombastic_score INTEGER,
                bullets TEXT,
                FOREIGN KEY (run_id) REFERENCES runs(id)
            );
            CREATE TABLE IF NOT EXISTS orders (
                run_id INTEGER NOT NULL,
                symbol TEXT NOT NULL,
                side TEXT,
                notional REAL,
                qty REAL,
                status TEXT,
                order_id TEXT,
                reason TEXT,
                error TEXT,
                FOREIGN KEY (run_id) REFERENCES runs(id)
            );
            CREATE TABLE IF NOT EXISTS baselines (
                key TEXT PRIMARY KEY,
                value REAL NOT NULL,
                created_at TEXT NOT NULL
            );
            """
        )
        self.conn.commit()

    # --- Baselines (inception anchors) --------------------------------------

    def get_or_set_baseline(self, key: str, value: float | None) -> float | None:
        """Return the stored baseline for key, creating it with `value` if absent."""
        if value is None:
            row = self.conn.execute(
                "SELECT value FROM baselines WHERE key = ?", (key,)
            ).fetchone()
            return row["value"] if row else None

        row = self.conn.execute(
            "SELECT value FROM baselines WHERE key = ?", (key,)
        ).fetchone()
        if row:
            return row["value"]
        self.conn.execute(
            "INSERT INTO baselines (key, value, created_at) VALUES (?, ?, ?)",
            (key, value, _now()),
        )
        self.conn.commit()
        return value

    # --- Run persistence -----------------------------------------------------

    def record_run(
        self,
        kind: str,
        scored: list[ScoredTicker],
        orders: list[OrderExecution],
        portfolio_value: float | None,
        benchmark: BenchmarkResult | None,
    ) -> int:
        cur = self.conn.execute(
            "INSERT INTO runs (run_at, kind, portfolio_value, benchmark_symbol, benchmark_value) "
            "VALUES (?, ?, ?, ?, ?)",
            (
                _now(),
                kind,
                portfolio_value,
                benchmark.symbol if benchmark else None,
                benchmark.current_value if benchmark else None,
            ),
        )
        run_id = cur.lastrowid

        for st in scored:
            self.conn.execute(
                "INSERT INTO scores (run_id, symbol, price, price_change_pct, bombastic_score, bullets) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    st.symbol,
                    st.candidate.price,
                    st.candidate.price_change_pct,
                    st.score.bombastic_score,
                    json.dumps(st.score.bullets),
                ),
            )

        for o in orders:
            self.conn.execute(
                "INSERT INTO orders (run_id, symbol, side, notional, qty, status, order_id, reason, error) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (run_id, o.symbol, o.side, o.notional, o.qty, o.status, o.order_id, o.reason, o.error),
            )

        self.conn.commit()
        return run_id

    def close(self) -> None:
        self.conn.close()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()
