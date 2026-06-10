"""Render the two reports + order executions into HTML and plaintext email bodies."""

from __future__ import annotations

import html
from datetime import datetime, timezone

from .models import BenchmarkResult, OrderExecution, ScoredTicker


def build_email(
    kind: str,
    scored: list[ScoredTicker],
    orders: list[OrderExecution],
    portfolio_value: float | None,
    portfolio_return_pct: float | None,
    benchmark: BenchmarkResult | None,
) -> tuple[str, str, str]:
    """Return (subject, html_body, text_body)."""
    ranked = sorted(scored, key=lambda s: s.score.bombastic_score, reverse=True)
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    top = ranked[0].symbol if ranked else "—"
    subject = f"💥 Bombastic Bot — {kind} report ({now}) — top: {top}"

    text = _text_body(kind, now, ranked, orders, portfolio_value, portfolio_return_pct, benchmark)
    html_body = _html_body(kind, now, ranked, orders, portfolio_value, portfolio_return_pct, benchmark)
    return subject, html_body, text


# --- Plaintext ---------------------------------------------------------------

def _text_body(kind, now, ranked, orders, pv, pr, benchmark) -> str:
    lines = [f"BOMBASTIC BOT — {kind} report", now, ""]

    lines.append("=== REPORT 1: BOMBASTIC SCORES ===")
    for st in ranked:
        chg = st.candidate.price_change_pct
        chg_s = f"{chg:+.2f}%" if chg is not None else "n/a"
        price_s = f"${st.candidate.price:.2f}" if st.candidate.price is not None else "n/a"
        lines.append(f"[{st.score.bombastic_score:3d}] {st.symbol:6s} {price_s:>9s} ({chg_s})")
        for b in st.score.bullets:
            lines.append(f"        • {b}")
    lines.append("")

    lines.append("=== REPORT 2: PORTFOLIO vs BENCHMARK ===")
    lines.append(f"Portfolio value: {_money(pv)}")
    lines.append(f"Portfolio return (since inception): {_pct(pr)}")
    if benchmark:
        tag = f"{benchmark.symbol}{' (fallback)' if benchmark.used_fallback else ''}"
        lines.append(f"Benchmark {tag} return: {_pct(benchmark.return_pct)}")
        lines.append(f"Relative (portfolio - benchmark): {_relative(pr, benchmark.return_pct)}")
    lines.append("")

    lines.append("=== ORDER EXECUTIONS ===")
    if not orders:
        lines.append("(no orders this run)")
    for o in orders:
        amt = _money(o.notional) if o.notional is not None else (f"{o.qty} sh" if o.qty else "full")
        line = f"{o.side.upper():4s} {o.symbol:6s} {amt:>10s}  [{o.status}]  {o.reason}"
        if o.error:
            line += f"  ERROR: {o.error}"
        lines.append(line)

    return "\n".join(lines)


# --- HTML --------------------------------------------------------------------

def _html_body(kind, now, ranked, orders, pv, pr, benchmark) -> str:
    rows = []
    for st in ranked:
        chg = st.candidate.price_change_pct
        chg_s = f"{chg:+.2f}%" if chg is not None else "n/a"
        chg_color = "#1a7f37" if (chg or 0) >= 0 else "#cf222e"
        price_s = f"${st.candidate.price:.2f}" if st.candidate.price is not None else "n/a"
        bullets = "".join(f"<li>{html.escape(b)}</li>" for b in st.score.bullets)
        rows.append(
            f"""
            <tr>
              <td style="text-align:center;font-weight:700;font-size:18px;">{st.score.bombastic_score}</td>
              <td style="font-weight:600;">{html.escape(st.symbol)}<br>
                  <span style="color:#666;font-weight:400;font-size:12px;">{html.escape(st.candidate.name or '')}</span></td>
              <td style="text-align:right;">{price_s}</td>
              <td style="text-align:right;color:{chg_color};">{chg_s}</td>
              <td><ul style="margin:0;padding-left:18px;">{bullets}</ul></td>
            </tr>"""
        )

    order_rows = []
    for o in orders:
        amt = _money(o.notional) if o.notional is not None else (f"{o.qty} sh" if o.qty else "full")
        side_color = "#1a7f37" if o.side == "buy" else "#cf222e"
        status = html.escape(o.status) + (f" — {html.escape(o.error)}" if o.error else "")
        order_rows.append(
            f"""
            <tr>
              <td style="color:{side_color};font-weight:700;">{o.side.upper()}</td>
              <td style="font-weight:600;">{html.escape(o.symbol)}</td>
              <td style="text-align:right;">{amt}</td>
              <td>{html.escape(o.reason)}</td>
              <td>{status}</td>
            </tr>"""
        )
    if not order_rows:
        order_rows.append('<tr><td colspan="5" style="color:#666;">No orders this run.</td></tr>')

    bench_block = ""
    if benchmark:
        tag = f"{html.escape(benchmark.symbol)}{' (fallback)' if benchmark.used_fallback else ''}"
        bench_block = f"""
            <tr><td>Benchmark {tag} return</td><td style="text-align:right;">{_pct(benchmark.return_pct)}</td></tr>
            <tr><td>Relative (portfolio − benchmark)</td><td style="text-align:right;">{_relative(pr, benchmark.return_pct)}</td></tr>"""

    return f"""\
<!DOCTYPE html>
<html><body style="font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#1f2328;max-width:760px;margin:0 auto;">
  <h1 style="font-size:22px;">💥 Bombastic Bot — {html.escape(kind)} report</h1>
  <p style="color:#666;margin-top:-8px;">{now}</p>

  <h2 style="font-size:18px;border-bottom:2px solid #eee;padding-bottom:4px;">Report 1 — Bombastic scores</h2>
  <table style="width:100%;border-collapse:collapse;font-size:14px;">
    <thead><tr style="background:#f6f8fa;text-align:left;">
      <th style="text-align:center;">Score</th><th>Ticker</th>
      <th style="text-align:right;">Price</th><th style="text-align:right;">Δ</th><th>Why</th>
    </tr></thead>
    <tbody>{''.join(rows) if rows else '<tr><td colspan="5">No tickers scored.</td></tr>'}</tbody>
  </table>

  <h2 style="font-size:18px;border-bottom:2px solid #eee;padding-bottom:4px;">Report 2 — Portfolio vs benchmark</h2>
  <table style="width:100%;border-collapse:collapse;font-size:14px;">
    <tr><td>Portfolio value</td><td style="text-align:right;">{_money(pv)}</td></tr>
    <tr><td>Portfolio return (since inception)</td><td style="text-align:right;">{_pct(pr)}</td></tr>
    {bench_block}
  </table>

  <h2 style="font-size:18px;border-bottom:2px solid #eee;padding-bottom:4px;">Order executions</h2>
  <table style="width:100%;border-collapse:collapse;font-size:14px;">
    <thead><tr style="background:#f6f8fa;text-align:left;">
      <th>Side</th><th>Ticker</th><th style="text-align:right;">Amount</th><th>Reason</th><th>Status</th>
    </tr></thead>
    <tbody>{''.join(order_rows)}</tbody>
  </table>

  <p style="color:#999;font-size:12px;margin-top:24px;">
    For fun only. Paper trading. Not financial advice. Scores are one LLM's
    subjective interpretation of "Bombasticness" from news headlines.</p>
</body></html>"""


# --- formatting helpers ------------------------------------------------------

def _money(v: float | None) -> str:
    return f"${v:,.2f}" if v is not None else "n/a"


def _pct(v: float | None) -> str:
    return f"{v:+.2f}%" if v is not None else "n/a"


def _relative(a: float | None, b: float | None) -> str:
    if a is None or b is None:
        return "n/a"
    return f"{a - b:+.2f} pts"
