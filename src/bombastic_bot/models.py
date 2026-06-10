"""Plain data structures passed between modules."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Headline:
    headline: str
    summary: str
    created_at: str  # ISO timestamp
    source: str = ""


@dataclass
class Candidate:
    """A ticker that passed the universe filter, with its news + quote."""

    symbol: str
    name: str = ""
    price: float | None = None
    prev_close: float | None = None
    avg_dollar_volume: float | None = None
    headlines: list[Headline] = field(default_factory=list)

    @property
    def price_change_pct(self) -> float | None:
        if self.price is None or self.prev_close in (None, 0):
            return None
        return (self.price - self.prev_close) / self.prev_close * 100.0


@dataclass
class Score:
    """Claude's bombastic verdict for one ticker."""

    symbol: str
    bombastic_score: int
    bullets: list[str]


@dataclass
class ScoredTicker:
    """A candidate joined with its score — the unit the report renders."""

    candidate: Candidate
    score: Score

    @property
    def symbol(self) -> str:
        return self.candidate.symbol


@dataclass
class OrderExecution:
    symbol: str
    side: str           # "buy" | "sell"
    notional: float | None
    qty: float | None
    status: str
    order_id: str = ""
    reason: str = ""     # human-readable why (e.g. "startup buy", "swap out")
    error: str = ""


@dataclass
class BenchmarkResult:
    symbol: str           # the symbol actually used (may be the fallback)
    used_fallback: bool
    start_value: float | None
    current_value: float | None

    @property
    def return_pct(self) -> float | None:
        if self.start_value in (None, 0) or self.current_value is None:
            return None
        return (self.current_value - self.start_value) / self.start_value * 100.0
