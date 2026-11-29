"""Example price table and per-record cost.

Prices are USD per one million tokens. Cache reads are billed at
``cache_read`` and cache writes at ``cache_write``. Savings are the discount
on cache reads versus paying the input rate for those tokens. A cache-write
premium is part of cost and is not subtracted from savings.

The shipped table is explicitly example data. Pass ``--prices`` with a file
in the same shape before treating a report as a bill.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from importlib.resources import files
from pathlib import Path
from typing import Mapping

from tokenmeter.errors import PriceError
from tokenmeter.models import UsageRecord

_MILLION = Decimal(1_000_000)
_SEPARATORS = "-.:_"
_VENDOR_PREFIXES = ("anthropic.", "amazon.", "meta.", "openai.", "us.", "eu.")


@dataclass(frozen=True)
class ModelRate:
    """USD per million tokens for one model."""

    input: Decimal
    output: Decimal
    cache_read: Decimal
    cache_write: Decimal


@dataclass(frozen=True)
class ModelPrice:
    """The rate applied to one logged model id."""

    model: str
    rate_key: str
    match: str
    input: Decimal
    output: Decimal
    cache_read: Decimal
    cache_write: Decimal


@dataclass(frozen=True)
class PricedRecord:
    """A usage record plus its cost breakdown."""

    record: UsageRecord
    price: ModelPrice
    input_cost: Decimal
    output_cost: Decimal
    cache_read_cost: Decimal
    cache_write_cost: Decimal
    savings: Decimal

    @property
    def cost(self) -> Decimal:
        return self.input_cost + self.output_cost + self.cache_read_cost + self.cache_write_cost


@dataclass
class PriceTable:
    """Editable pricing table loaded from JSON."""

    currency: str
    unit: str
    models: dict[str, ModelRate]
    aliases: dict[str, str]
    defaults: ModelRate
    example_notice: str | None = None
    unknown_models: list[str] = field(default_factory=list)
    _seen_unknown: set[str] = field(default_factory=set)

    def resolve(self, model: str) -> ModelPrice:
        """Match a logged model id to a rate.

        Order for the id and for the id with a vendor prefix removed:
        exact model, alias, then the longest priced key that matches on a
        ``-``, ``.``, ``:``, or ``_`` boundary. Anything else uses defaults.
        """

        for candidate in _candidates(model):
            if candidate in self.models:
                match = "exact" if candidate == model else "normalized"
                return self._price(model, candidate, match, self.models[candidate])
            alias = self.aliases.get(candidate)
            if alias is not None:
                return self._price(model, alias, "alias", self.models[alias])
            prefix = self._longest_prefix(candidate)
            if prefix is not None:
                return self._price(model, prefix, "prefix", self.models[prefix])
        if model not in self._seen_unknown:
            self._seen_unknown.add(model)
            self.unknown_models.append(model)
        return self._price(model, "*", "default", self.defaults)

    def _longest_prefix(self, model: str) -> str | None:
        for key in sorted(self.models, key=len, reverse=True):
            if len(model) > len(key) and model.startswith(key) and model[len(key)] in _SEPARATORS:
                return key
        return None

    @staticmethod
    def _price(model: str, rate_key: str, match: str, rate: ModelRate) -> ModelPrice:
        return ModelPrice(
            model=model,
            rate_key=rate_key,
            match=match,
            input=rate.input,
            output=rate.output,
            cache_read=rate.cache_read,
            cache_write=rate.cache_write,
        )


def load_prices(path: str | None = None) -> PriceTable:
    """Load a price table. ``None`` uses the shipped example table."""

    if path is None:
        text = _builtin_price_text()
        source = "built-in example prices"
    else:
        try:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
        except UnicodeDecodeError as exc:
            raise PriceError(f"cannot read prices {path}: not utf-8") from exc
        except OSError as exc:
            message = exc.strerror or str(exc)
            raise PriceError(f"cannot read prices {path}: {message}") from exc
        source = path
    try:
        payload = json.loads(text, parse_float=Decimal)
    except json.JSONDecodeError as exc:
        raise PriceError(f"invalid price table {source}: {exc.msg}") from exc
    if not isinstance(payload, dict):
        raise PriceError(f"invalid price table {source}: expected an object")
    return _table_from_object(payload, source)


def _builtin_price_text() -> str:
    try:
        return files("tokenmeter").joinpath("prices.json").read_text(encoding="utf-8")
    except OSError:
        fallback = Path(__file__).with_name("prices.json")
        if not fallback.is_file():
            raise PriceError("built-in example prices are missing") from None
        return fallback.read_text(encoding="utf-8")


def price_records(records: list[UsageRecord], table: PriceTable) -> list[PricedRecord]:
    return [price_record(record, table) for record in records]


def price_record(record: UsageRecord, table: PriceTable) -> PricedRecord:
    rate = table.resolve(record.model)
    input_cost = _charge(record.input_tokens, rate.input)
    output_cost = _charge(record.output_tokens, rate.output)
    cache_read_cost = _charge(record.cache_read_tokens, rate.cache_read)
    cache_write_cost = _charge(record.cache_write_tokens, rate.cache_write)
    savings = _charge(record.cache_read_tokens, rate.input - rate.cache_read)
    return PricedRecord(
        record=record,
        price=rate,
        input_cost=input_cost,
        output_cost=output_cost,
        cache_read_cost=cache_read_cost,
        cache_write_cost=cache_write_cost,
        savings=savings,
    )


def _charge(tokens: int, price_per_million: Decimal) -> Decimal:
    return Decimal(tokens) * price_per_million / _MILLION


def _candidates(model: str) -> list[str]:
    """The logged id plus the same id with vendor prefixes peeled off.

    Bedrock ids often look like ``us.anthropic.claude-3-5-sonnet-...``.
    Peeling ``us.`` and then ``anthropic.`` leaves the priced model key.
    """

    found: list[str] = []
    pending = [model]
    while pending:
        current = pending.pop(0)
        if not current or current in found:
            continue
        found.append(current)
        for prefix in _VENDOR_PREFIXES:
            if current.startswith(prefix):
                pending.append(current[len(prefix) :])
    return found


def _table_from_object(payload: Mapping[str, object], source: str) -> PriceTable:
    unit = payload.get("unit", "per_million_tokens")
    if unit != "per_million_tokens":
        raise PriceError(f"{source}: unit must be per_million_tokens")
    currency = payload.get("currency", "USD")
    if not isinstance(currency, str) or not currency.strip():
        raise PriceError(f"{source}: currency must be a string")
    models_raw = payload.get("models", {})
    defaults_raw = payload.get("defaults")
    aliases_raw = payload.get("aliases", {})
    if not isinstance(models_raw, dict):
        raise PriceError(f"{source}: models must be an object")
    if not isinstance(defaults_raw, dict):
        raise PriceError(f"{source}: defaults must be an object")
    if not isinstance(aliases_raw, dict):
        raise PriceError(f"{source}: aliases must be an object")

    models = {name: _rate(rate, f"{source} model {name}") for name, rate in models_raw.items()}
    if not all(isinstance(name, str) and name.strip() for name in models):
        raise PriceError(f"{source}: model names must be non-empty strings")
    defaults = _rate(defaults_raw, f"{source} defaults")

    aliases: dict[str, str] = {}
    for alias, target in aliases_raw.items():
        if not isinstance(alias, str) or not alias.strip():
            raise PriceError(f"{source}: alias names must be non-empty strings")
        if not isinstance(target, str) or target not in models:
            raise PriceError(f"{source}: alias {alias!r} must point at a model in the table")
        aliases[alias] = target

    notice = payload.get("_notice")
    example_notice = notice.strip() if isinstance(notice, str) and notice.strip() else None
    return PriceTable(
        currency=currency.strip(),
        unit=unit,
        models=models,
        aliases=aliases,
        defaults=defaults,
        example_notice=example_notice,
    )


def _rate(data: object, label: str) -> ModelRate:
    if not isinstance(data, dict):
        raise PriceError(f"{label} must be an object")
    if "input" not in data or "output" not in data:
        raise PriceError(f"{label} needs input and output prices")
    input_price = _money(data["input"], f"{label}.input")
    output_price = _money(data["output"], f"{label}.output")
    if "cache_read" in data:
        cache_read = _money(data["cache_read"], f"{label}.cache_read")
    else:
        cache_read = input_price
    if "cache_write" in data:
        cache_write = _money(data["cache_write"], f"{label}.cache_write")
    else:
        cache_write = input_price
    return ModelRate(input_price, output_price, cache_read, cache_write)


def _money(value: object, label: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise PriceError(f"{label} must be a number")
    if isinstance(value, (int, Decimal)):
        amount = Decimal(value)
    elif isinstance(value, str):
        try:
            amount = Decimal(value)
        except InvalidOperation as exc:
            raise PriceError(f"{label} must be a number") from exc
    else:
        raise PriceError(f"{label} must be a number")
    if not amount.is_finite() or amount < 0:
        raise PriceError(f"{label} must be >= 0")
    return amount
