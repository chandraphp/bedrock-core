"""Per-model list prices for cost estimation (issue #22).

All prices are USD per 1 million tokens, captured from the providers'
public pricing pages on 2026-12-16:

- Anthropic: https://www.anthropic.com/pricing
- OpenAI: https://openai.com/api/pricing/

They are estimates, not billing data. To override, pass your own table
to ``estimate_cost(..., prices=...)`` or update ``DEFAULT_PRICES``. A
model that is not in the table returns ``usd: None`` with a note
instead of a silent zero.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

PRICE_SOURCE_DATE = "2026-12-16"


@dataclass(frozen=True)
class ModelPrice:
    """List price for one model, USD per 1 million input/output tokens."""

    input_per_million: float
    output_per_million: float


DEFAULT_PRICES: dict[str, ModelPrice] = {
    # Anthropic
    "claude-opus-4-5": ModelPrice(5.00, 25.00),
    "claude-sonnet-4-5": ModelPrice(3.00, 15.00),
    "claude-sonnet-4-6": ModelPrice(3.00, 15.00),
    "claude-haiku-4-5": ModelPrice(1.00, 5.00),
    # OpenAI
    "gpt-4o": ModelPrice(2.50, 10.00),
    "gpt-4o-mini": ModelPrice(0.15, 0.60),
    "gpt-4.1": ModelPrice(2.00, 8.00),
    "gpt-4.1-mini": ModelPrice(0.40, 1.60),
    "gpt-4.1-nano": ModelPrice(0.10, 0.40),
}


def estimate_cost(
    model: str,
    usage: Mapping[str, Any],
    prices: Mapping[str, ModelPrice] | None = None,
) -> dict[str, Any]:
    """Estimate USD cost from token usage, or explain why it is unknown.

    ``usage`` uses the provider reporting keys ``prompt_tokens`` and
    ``completion_tokens``. Unknown models return ``usd: None`` with a note.
    """
    table = DEFAULT_PRICES if prices is None else prices
    price = table.get(model)
    if price is None:
        return {
            "usd": None,
            "note": (
                f"no list price for model {model!r}; add it to pricing.py "
                "or pass a price table"
            ),
        }
    prompt_tokens = int(usage.get("prompt_tokens", 0))
    completion_tokens = int(usage.get("completion_tokens", 0))
    usd = (
        prompt_tokens * price.input_per_million
        + completion_tokens * price.output_per_million
    ) / 1_000_000
    return {
        "usd": round(usd, 6),
        "note": f"estimated from {PRICE_SOURCE_DATE} list prices, not billed",
    }
