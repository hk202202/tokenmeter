"""Shared fixtures for tokenmeter tests."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from tokenmeter.models import UsageRecord
from tokenmeter.pricing import ModelRate, PriceTable, price_record

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


@pytest.fixture
def repo_root() -> Path:
    return ROOT


def utc(text: str) -> datetime:
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    parsed = datetime.fromisoformat(text)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def flat_table() -> PriceTable:
    """$1 per million input tokens. Every other rate is zero."""

    rate = ModelRate(Decimal("1"), Decimal("0"), Decimal("0"), Decimal("0"))
    return PriceTable(
        currency="USD",
        unit="per_million_tokens",
        models={"m": rate},
        aliases={},
        defaults=rate,
    )


def call(tokens: int, when: str | None, **kwargs: object) -> UsageRecord:
    return UsageRecord(
        provider=str(kwargs.get("provider", "openai")),
        model=str(kwargs.get("model", "m")),
        timestamp=utc(when) if when else None,
        input_tokens=tokens,
        output_tokens=int(kwargs.get("output_tokens", 0)),
        cache_read_tokens=int(kwargs.get("cache_read_tokens", 0)),
        cache_write_tokens=int(kwargs.get("cache_write_tokens", 0)),
        feature=kwargs.get("feature") if isinstance(kwargs.get("feature"), str) else None,
        user=kwargs.get("user") if isinstance(kwargs.get("user"), str) else None,
    )


def priced_call(tokens: int, when: str | None, **kwargs: object):
    return price_record(call(tokens, when, **kwargs), flat_table())


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
