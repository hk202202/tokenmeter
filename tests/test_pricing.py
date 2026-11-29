"""Example prices, matching, and the cost formula."""

from __future__ import annotations

from decimal import Decimal

import pytest

from tokenmeter.cache import cache_stats
from tokenmeter.errors import PriceError
from tokenmeter.models import UsageRecord
from tokenmeter.parsers.openai import parse_openai
from tokenmeter.pricing import ModelRate, PriceTable, load_prices, price_record


def _sample_table() -> PriceTable:
    def rate(raw: str) -> ModelRate:
        price = Decimal(raw)
        return ModelRate(price, Decimal("1"), price / Decimal(2), price)

    return PriceTable(
        currency="USD",
        unit="per_million_tokens",
        models={"gpt-4o": rate("2.5"), "gpt-4o-mini": rate("0.15")},
        aliases={"mini": "gpt-4o-mini"},
        defaults=rate("9"),
    )


def test_shipped_example_price_hand_calculation():
    record = parse_openai(
        {
            "model": "gpt-4o-mini",
            "timestamp": "2026-03-01T00:00:00Z",
            "usage": {
                "prompt_tokens": 1500,
                "completion_tokens": 200,
                "prompt_tokens_details": {"cached_tokens": 500},
            },
        }
    )
    priced = price_record(record, load_prices())
    # 1000 uncached * $0.15 / 1M = $0.00015
    # 500 cache-read * $0.075 / 1M = $0.0000375
    # 200 output * $0.60 / 1M = $0.00012
    assert priced.input_cost == Decimal("0.00015")
    assert priced.cache_read_cost == Decimal("0.0000375")
    assert priced.output_cost == Decimal("0.00012")
    assert priced.cache_write_cost == Decimal("0")
    assert priced.cost == Decimal("0.0003075")
    assert priced.savings == Decimal("0.0000375")
    assert cache_stats([priced]).hit_rate == Decimal(500) / Decimal(1500)

    table = load_prices()
    assert table.example_notice is not None
    assert "EXAMPLE" in table.example_notice
    assert "NOT" in table.example_notice


def test_longest_prefix_prefers_gpt4o_mini():
    table = _sample_table()
    dated_mini = table.resolve("gpt-4o-mini-2024-07-18")
    dated_full = table.resolve("gpt-4o-2024-08-06")
    assert dated_mini.rate_key == "gpt-4o-mini"
    assert dated_mini.match == "prefix"
    assert dated_mini.input == Decimal("0.15")
    assert dated_full.rate_key == "gpt-4o"
    assert dated_full.input == Decimal("2.5")
    assert table.resolve("gpt-4o").match == "exact"
    assert table.resolve("gpt-4o-mini").match == "exact"


def test_alias_vendor_prefix_and_region_prefix():
    table = load_prices()
    alias = table.resolve("claude-3-5-sonnet-latest")
    assert alias.match == "alias"
    assert alias.rate_key == "claude-3-5-sonnet"
    assert alias.input == Decimal("3")

    bedrock = table.resolve("anthropic.claude-3-5-sonnet-20241022-v2:0")
    assert bedrock.rate_key == "claude-3-5-sonnet"
    assert bedrock.input == Decimal("3")
    assert bedrock.cache_write == Decimal("3.75")

    regional = table.resolve("us.anthropic.claude-3-5-haiku-20241022-v1:0")
    assert regional.rate_key == "claude-3-5-haiku"
    assert regional.input == Decimal("0.80")

    sample = _sample_table()
    assert sample.resolve("mini").match == "alias"
    assert sample.resolve("mini").input == Decimal("0.15")


def test_unknown_model_records_default():
    table = load_prices()
    resolved = table.resolve("made-up-model")
    assert resolved.match == "default"
    assert resolved.input == Decimal("1")
    assert resolved.output == Decimal("2")
    assert resolved.cache_read == Decimal("0.1")
    assert resolved.cache_write == Decimal("1.25")
    table.resolve("made-up-model")
    assert table.unknown_models == ["made-up-model"]


def test_custom_price_file_and_cache_fallback(tmp_path):
    path = tmp_path / "prices.json"
    path.write_text(
        """
        {
          "currency": "USD",
          "defaults": {"input": 4, "output": 8, "cache_read": 1, "cache_write": 5},
          "models": {"flat": {"input": 1, "output": 0}}
        }
        """,
        encoding="utf-8",
    )
    table = load_prices(str(path))
    rate = table.resolve("flat")
    assert rate.match == "exact"
    assert rate.input == Decimal("1")
    assert rate.output == Decimal("0")
    assert rate.cache_read == Decimal("1")
    assert rate.cache_write == Decimal("1")
    assert table.example_notice is None

    shipped = load_prices().resolve("gpt-4o-mini")
    assert shipped.cache_read == Decimal("0.075")
    assert shipped.cache_write == Decimal("0.15")

    record = UsageRecord(
        provider="openai",
        model="flat",
        timestamp=None,
        input_tokens=1_000_000,
        output_tokens=0,
        cache_read_tokens=0,
        cache_write_tokens=0,
    )
    assert price_record(record, table).cost == Decimal("1")


def test_price_file_validation(tmp_path):
    negative = tmp_path / "negative.json"
    negative.write_text('{"defaults": {"input": -1, "output": 1}, "models": {}}\n', encoding="utf-8")
    with pytest.raises(PriceError, match=">="):
        load_prices(str(negative))

    bad_alias = tmp_path / "alias.json"
    bad_alias.write_text(
        """
        {
          "defaults": {"input": 1, "output": 1},
          "models": {"m": {"input": 1, "output": 1}},
          "aliases": {"x": "missing"}
        }
        """,
        encoding="utf-8",
    )
    with pytest.raises(PriceError, match="alias"):
        load_prices(str(bad_alias))

    bad_unit = tmp_path / "unit.json"
    bad_unit.write_text('{"unit": "per_token", "defaults": {"input": 1, "output": 1}}\n', encoding="utf-8")
    with pytest.raises(PriceError, match="per_million_tokens"):
        load_prices(str(bad_unit))
