"""Group priced calls into a cost report."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal

from tokenmeter.cache import hit_rate
from tokenmeter.errors import TokenmeterError
from tokenmeter.pricing import PricedRecord

GROUP_BY = ("model", "feature", "user")
NONE_KEY = "(none)"


@dataclass
class Row:
    """One group, or the totals line."""

    key: str
    requests: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    cost: Decimal = field(default_factory=lambda: Decimal(0))
    savings: Decimal = field(default_factory=lambda: Decimal(0))

    @property
    def hit_rate(self) -> Decimal:
        return hit_rate(self.input_tokens, self.cache_read_tokens, self.cache_write_tokens)


@dataclass(frozen=True)
class Report:
    """Grouped costs plus a totals row."""

    by: str
    currency: str
    rows: list[Row]
    totals: Row
    example_notice: str | None = None


def build_report(
    priced: list[PricedRecord],
    *,
    by: str,
    currency: str,
    example_notice: str | None = None,
) -> Report:
    if by not in GROUP_BY:
        choices = ", ".join(GROUP_BY)
        raise TokenmeterError(f"cannot group by {by!r} (expected {choices})")

    grouped: dict[str, Row] = {}
    for item in priced:
        key = _group_key(item, by)
        row = grouped.get(key)
        if row is None:
            row = Row(key=key)
            grouped[key] = row
        record = item.record
        row.requests += 1
        row.input_tokens += record.input_tokens
        row.output_tokens += record.output_tokens
        row.cache_read_tokens += record.cache_read_tokens
        row.cache_write_tokens += record.cache_write_tokens
        row.cost += item.cost
        row.savings += item.savings

    rows = sorted(grouped.values(), key=lambda row: (-row.cost, row.key))
    totals = Row(key="TOTAL")
    for row in rows:
        totals.requests += row.requests
        totals.input_tokens += row.input_tokens
        totals.output_tokens += row.output_tokens
        totals.cache_read_tokens += row.cache_read_tokens
        totals.cache_write_tokens += row.cache_write_tokens
        totals.cost += row.cost
        totals.savings += row.savings
    return Report(
        by=by,
        currency=currency,
        rows=rows,
        totals=totals,
        example_notice=example_notice,
    )


def _group_key(item: PricedRecord, by: str) -> str:
    record = item.record
    if by == "model":
        return record.model
    if by == "feature":
        return record.feature or NONE_KEY
    return record.user or NONE_KEY
