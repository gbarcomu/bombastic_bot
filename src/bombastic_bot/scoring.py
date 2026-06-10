"""Batched 'Bombasticness' scoring via Claude (Haiku).

All candidate tickers + their headlines are sent in a SINGLE request. The model
returns a structured JSON array of {symbol, bombastic_score, bullets}.

By design the model is told to invent its own interpretation of "Bombastic" and
is NOT allowed to ask for clarification.
"""

from __future__ import annotations

import json
import logging

import anthropic

from .config import Config
from .models import Candidate, Score

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """\
You are the scoring engine for a for-fun meme trading bot. Your job is to rate \
the "Bombasticness" of stocks based EXCLUSIVELY on their recent news.

"Bombastic" is deliberately undefined. You must invent and commit to your own \
interpretation of what makes a stock "bombastic" — think bold, loud, dramatic, \
attention-grabbing, larger-than-life energy. Do NOT ask for clarification and \
do NOT hedge about the definition; just apply a consistent interpretation across \
every stock in the batch.

Rules:
- Score each stock from 0 (utterly un-bombastic) to 100 (maximally bombastic).
- Base the score ONLY on the provided news. If a stock has weak/boring news, \
score it low. Ignore price, fundamentals, and anything not in the news.
- Provide EXACTLY two short bullet points, each quoting or paraphrasing a \
specific news item that justifies the score. No more, no fewer.
- Be consistent: the same kind of news should earn similar scores across stocks.
- Return one entry for every stock you are given, using the exact ticker symbol.
"""

# JSON schema for structured output. (No min/maxItems — enforced in the prompt
# and trimmed client-side, since structured outputs don't support array length.)
RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "scores": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "symbol": {"type": "string"},
                    "bombastic_score": {"type": "integer"},
                    "bullets": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["symbol", "bombastic_score", "bullets"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["scores"],
    "additionalProperties": False,
}


def score_candidates(candidates: list[Candidate], config: Config) -> list[Score]:
    if not candidates:
        return []

    client = anthropic.Anthropic(api_key=config.anthropic_api_key)
    user_payload = _build_user_payload(candidates)

    response = client.messages.create(
        model=config.anthropic_model,
        max_tokens=16000,
        system=[{"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral"}}],
        messages=[{"role": "user", "content": user_payload}],
        output_config={"format": {"type": "json_schema", "schema": RESPONSE_SCHEMA}},
    )

    text = next((b.text for b in response.content if b.type == "text"), "")
    raw = _parse_scores(text)

    valid_symbols = {c.symbol for c in candidates}
    scores: list[Score] = []
    for item in raw:
        symbol = str(item.get("symbol", "")).upper()
        if symbol not in valid_symbols:
            continue
        bullets = [str(b) for b in item.get("bullets", [])][:2]
        scores.append(
            Score(
                symbol=symbol,
                bombastic_score=_clamp_int(item.get("bombastic_score", 0)),
                bullets=bullets,
            )
        )
    log.info("Scored %d/%d tickers", len(scores), len(candidates))
    return scores


def _build_user_payload(candidates: list[Candidate]) -> str:
    blocks = ["Score the Bombasticness of the following stocks based only on their news.\n"]
    for cand in candidates:
        blocks.append(f"### {cand.symbol} — {cand.name}")
        if not cand.headlines:
            blocks.append("(no news)")
        for h in cand.headlines:
            line = f"- {h.headline}"
            if h.summary:
                line += f" — {h.summary}"
            blocks.append(line)
        blocks.append("")
    blocks.append(
        "Return a JSON object: {\"scores\": [{\"symbol\", \"bombastic_score\" (0-100), "
        "\"bullets\" (exactly 2)}]} with one entry per stock."
    )
    return "\n".join(blocks)


def _parse_scores(text: str) -> list[dict]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        # Be forgiving: try to extract the outermost JSON object.
        start, end = text.find("{"), text.rfind("}")
        if start == -1 or end == -1:
            log.error("Could not parse scoring response as JSON")
            return []
        try:
            data = json.loads(text[start : end + 1])
        except json.JSONDecodeError:
            log.error("Could not parse scoring response as JSON (second attempt)")
            return []
    return data.get("scores", []) if isinstance(data, dict) else []


def _clamp_int(value, lo: int = 0, hi: int = 100) -> int:
    try:
        return max(lo, min(hi, int(round(float(value)))))
    except (TypeError, ValueError):
        return 0
