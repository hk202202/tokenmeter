"""Budget comparison treats equal spend as within budget."""

from __future__ import annotations

from decimal import Decimal

import pytest

from tokenmeter.budget import evaluate, parse_budget
from tokenmeter.errors import TokenmeterError

from conftest import priced_call


def test_budget_under_equal_and_over():
    priced = [priced_call(1_000_000, "2026-03-01T00:00:00Z")]
    assert evaluate(priced, Decimal("2")).status == "ok"
    assert evaluate(priced, Decimal("1")).over is False
    assert evaluate(priced, Decimal("1")).status == "ok"
    assert evaluate(priced, Decimal("0.5")).over is True
    assert evaluate(priced, Decimal("0.5")).status == "over"
    assert evaluate([], Decimal("0")).status == "ok"

    assert parse_budget("1.50") == Decimal("1.50")
    assert parse_budget("0") == Decimal("0")
    with pytest.raises(TokenmeterError, match="invalid budget"):
        parse_budget("nope")
    with pytest.raises(TokenmeterError, match=">="):
        parse_budget("-1")
