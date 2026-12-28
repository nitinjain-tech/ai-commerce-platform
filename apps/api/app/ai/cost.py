from decimal import ROUND_HALF_UP, Decimal
from typing import Optional

from app.ai.types import ModelCatalogEntry

_ONE_MILLION = Decimal("1000000")
_QUANT = Decimal("0.000001")


def estimate_cost_usd(
    prompt_tokens: int,
    completion_tokens: int,
    model_entry: Optional[ModelCatalogEntry],
) -> Decimal:
    """Calculate exact USD cost estimate using Decimal arithmetic (never floats)."""
    if not model_entry:
        return Decimal("0.000000")
    input_cost = (Decimal(max(prompt_tokens, 0)) / _ONE_MILLION) * model_entry.input_cost_per_1m_usd
    output_cost = (
        Decimal(max(completion_tokens, 0)) / _ONE_MILLION
    ) * model_entry.output_cost_per_1m_usd
    return (input_cost + output_cost).quantize(_QUANT, rounding=ROUND_HALF_UP)


def estimate_text_tokens(text: str) -> int:
    """Conservative heuristic (~4 chars/token) when a provider omits usage metadata."""
    cleaned = text or ""
    if not cleaned:
        return 0
    return max(1, (len(cleaned) + 3) // 4)
