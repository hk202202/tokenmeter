"""Prompt-cache hit rate and savings."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from tokenmeter.pricing import PricedRecord


@dataclass(frozen=True)
class CacheStats:
    """Aggregate prompt-cache figures for a set of priced calls.

    ``hit_rate`` is cache-read tokens divided by every prompt-side token
    (uncached input, cache reads, and cache writes). ``savings`` is the
    discount on those reads versus the input price. Cache-write premiums
    stay in the cost and are not subtracted here.
    """

    input_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    hit_rate: Decimal
    savings: Decimal


def hit_rate(input_tokens: int, cache_read_tokens: int, cache_write_tokens: int) -> Decimal:
    prompt_tokens = input_tokens + cache_read_tokens + cache_write_tokens
    if prompt_tokens == 0:
        return Decimal(0)
    return Decimal(cache_read_tokens) / Decimal(prompt_tokens)


def cache_stats(priced: list[PricedRecord]) -> CacheStats:
    input_tokens = 0
    cache_read_tokens = 0
    cache_write_tokens = 0
    savings = Decimal(0)
    for item in priced:
        input_tokens += item.record.input_tokens
        cache_read_tokens += item.record.cache_read_tokens
        cache_write_tokens += item.record.cache_write_tokens
        savings += item.savings
    return CacheStats(
        input_tokens=input_tokens,
        cache_read_tokens=cache_read_tokens,
        cache_write_tokens=cache_write_tokens,
        hit_rate=hit_rate(input_tokens, cache_read_tokens, cache_write_tokens),
        savings=savings,
    )
