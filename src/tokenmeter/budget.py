"""Compare total spend with a budget."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from tokenmeter.errors import TokenmeterError
from tokenmeter.pricing import PricedRecord


@dataclass(frozen=True)
class BudgetResult:
    """Total spend against one budget. Equal spend is still within budget."""

    spend: Decimal
    budget: Decimal

    @property
    def over(self) -> bool:
        return self.spend > self.budget

    @property
    def status(self) -> str:
        return "over" if self.over else "ok"


def evaluate(priced: list[PricedRecord], budget: Decimal) -> BudgetResult:
    spend = sum((item.cost for item in priced), Decimal(0))
    return BudgetResult(spend=spend, budget=budget)


def parse_budget(text: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise TokenmeterError(f"invalid budget {text!r}") from exc
    if not value.is_finite() or value < 0:
        raise TokenmeterError(f"budget must be >= 0, got {text}")
    return value
