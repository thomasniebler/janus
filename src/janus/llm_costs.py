"""Estimated cost of LLM usage, from the prices the operator configured (``settings.llm_prices``).

Janus knows no price list of its own: prices change, and a local model costs nothing. A model without a configured
price has no estimate, and a sum that includes such a model is ``None`` rather than too low.
"""

from __future__ import annotations

from collections.abc import Iterable

from janus.config import settings

MILLION = 1_000_000


def price_of(model: str | None) -> tuple[float, float] | None:
    """Dollars per million input and output tokens of ``provider/model``, or ``None`` when no price is set."""
    price = settings.llm_prices.get(model or "")
    if not price or len(price) != 2:  # noqa: PLR2004 - input and output
        return None
    return float(price[0]), float(price[1])


def estimate(model: str | None, input_tokens: int, output_tokens: int) -> float | None:
    """The estimated dollars of one model's usage; ``0.0`` for no tokens, ``None`` without a price."""
    if not input_tokens and not output_tokens:
        return 0.0
    price = price_of(model)
    if price is None:
        return None
    return round((input_tokens * price[0] + output_tokens * price[1]) / MILLION, 6)


def total(usages: Iterable[tuple[str | None, int, int]]) -> float | None:
    """The estimated dollars of several ``(model, input, output)`` usages; ``None`` if one has tokens but no price."""
    parts = [estimate(model, input_tokens, output_tokens) for model, input_tokens, output_tokens in usages]
    if any(part is None for part in parts):
        return None
    return round(sum(part for part in parts if part is not None), 6)


__all__ = ["estimate", "price_of", "total"]
