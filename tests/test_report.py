"""Grouped cost reports, including cache hit rate on the totals."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from tokenmeter.errors import TokenmeterError
from tokenmeter.pricing import price_records
from tokenmeter.render import render_report
from tokenmeter.report import build_report

from conftest import call, flat_table


def _priced():
    records = [
        call(0, "2026-03-01T00:00:00Z", model="a", feature="search", user="alice", cache_read_tokens=100),
        call(300, "2026-03-02T00:00:00Z", model="b"),
    ]
    return price_records(records, flat_table())


def test_group_by_model_totals_use_token_hit_rate():
    report = build_report(_priced(), by="model", currency="USD")
    assert [row.key for row in report.rows] == ["b", "a"]
    assert report.rows[0].hit_rate == Decimal("0")
    assert report.rows[1].hit_rate == Decimal("1")
    assert report.totals.requests == 2
    assert report.totals.input_tokens == 300
    assert report.totals.cache_read_tokens == 100
    # 100 cache reads / 400 prompt tokens, not the average of 0 and 1.
    assert report.totals.hit_rate == Decimal("0.25")
    assert report.totals.cost == Decimal("0.0003")
    assert report.totals.savings == Decimal("0.0001")


def test_group_by_feature_and_user():
    priced = _priced()
    by_feature = build_report(priced, by="feature", currency="USD")
    assert [row.key for row in by_feature.rows] == ["(none)", "search"]
    by_user = build_report(priced, by="user", currency="USD")
    assert {row.key for row in by_user.rows} == {"(none)", "alice"}
    with pytest.raises(TokenmeterError, match="cannot group"):
        build_report(priced, by="provider", currency="USD")


def test_markdown_json_empty_and_pipe_escape():
    report = build_report(_priced(), by="model", currency="USD")
    markdown = render_report(report, "markdown")
    assert "| model |" in markdown
    assert "25.0%" in markdown
    assert "prompt-cache hit rate: 25.0%" in markdown

    payload = json.loads(render_report(report, "json"))
    assert payload["by"] == "model"
    assert payload["currency"] == "USD"
    assert payload["example_prices"] is False
    assert payload["totals"]["requests"] == 2
    assert payload["totals"]["hit_rate"] == pytest.approx(0.25)
    assert payload["totals"]["cost_usd"] == pytest.approx(0.0003)

    piped = build_report(
        price_records([call(10, None, model="a|b")], flat_table()),
        by="model",
        currency="USD",
        example_notice="EXAMPLE",
    )
    rendered = render_report(piped, "markdown")
    assert r"a\|b" in rendered
    assert "example prices" in rendered

    empty = build_report([], by="model", currency="USD")
    text = render_report(empty, "table")
    assert "no usage records" in text
    assert "TOTAL" in text
    assert empty.totals.hit_rate == Decimal("0")
    assert empty.totals.cost == Decimal("0")
