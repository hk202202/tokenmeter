"""Text, Markdown, and JSON renderers."""

from __future__ import annotations

import json
import re
from decimal import ROUND_HALF_UP, Decimal

from tokenmeter.budget import BudgetResult
from tokenmeter.report import Report, Row
from tokenmeter.spikes import SpikeReport

_MONEY = Decimal("0.00000001")
_RATE = Decimal("0.000001")
_PERCENT = Decimal("0.1")
_RATIO = Decimal("0.01")
_DECIMAL = re.compile(r'\{\s*"__decimal__":\s*"(-?(?:\d+\.\d+|\d+))"\s*\}')

_EXAMPLE_NOTE = "note: example prices for verification, not live vendor rates"
_REPORT_ALIGN = ("left", "right", "right", "right", "right", "right", "right", "right", "right")


def render_report(report: Report, fmt: str) -> str:
    if fmt == "json":
        return dumps(_report_payload(report))
    headers = [
        report.by,
        "requests",
        "input",
        "cache_read",
        "cache_write",
        "output",
        "hit_rate",
        "cost_usd",
        "savings_usd",
    ]
    cells = [_report_cells(row) for row in report.rows]
    cells.append(_report_cells(report.totals))
    if fmt == "table":
        table = render_table(headers, cells, _REPORT_ALIGN)
    else:
        table = render_markdown(headers, cells, _REPORT_ALIGN)
    lines = []
    if report.totals.requests == 0:
        lines.append("no usage records")
    lines.append(table.rstrip("\n"))
    lines.append(
        "prompt-cache hit rate: "
        f"{format_percent(report.totals.hit_rate)}    "
        f"savings_usd: {format_money(report.totals.savings)}"
    )
    if report.example_notice:
        lines.append(_EXAMPLE_NOTE)
    return "\n".join(lines) + "\n"


def render_spikes(found: SpikeReport, fmt: str, *, example_prices: bool) -> str:
    if fmt == "json":
        return dumps(_spike_payload(found, example_prices=example_prices))
    lines = [_spike_summary(found)]
    if found.skipped_without_timestamp:
        count = found.skipped_without_timestamp
        noun = "record" if count == 1 else "records"
        lines.append(f"skipped {count} {noun} with no timestamp")
    if found.spikes:
        headers = ["bucket", "spend_usd", "median_usd", "ratio", "threshold_usd"]
        rows = [
            [
                item.bucket,
                format_money(item.spend),
                format_money(item.median or Decimal(0)),
                format_ratio(item.ratio),
                format_money(item.threshold or Decimal(0)),
            ]
            for item in found.spikes
        ]
        lines.append(render_table(headers, rows, ("left", "right", "right", "right", "right")).rstrip("\n"))
    if example_prices:
        lines.append(_EXAMPLE_NOTE)
    return "\n".join(lines) + "\n"


def render_check(result: BudgetResult, fmt: str, *, currency: str, example_prices: bool) -> str:
    if fmt == "json":
        return dumps(
            {
                "currency": currency,
                "spend_usd": _money(result.spend),
                "budget_usd": _money(result.budget),
                "status": result.status,
                "over": result.over,
                "example_prices": example_prices,
            }
        )
    lines = [
        f"spend_usd={format_money(result.spend)} "
        f"budget_usd={format_money(result.budget)} "
        f"status={result.status}"
    ]
    if example_prices:
        lines.append(_EXAMPLE_NOTE)
    return "\n".join(lines) + "\n"


def render_table(headers: list[str], rows: list[list[str]], align: tuple[str, ...]) -> str:
    widths = [len(header) for header in headers]
    for row in rows:
        for index, cell in enumerate(row):
            widths[index] = max(widths[index], len(cell))

    def line(cells: list[str]) -> str:
        padded = []
        for index, cell in enumerate(cells):
            if align[index] == "right":
                padded.append(cell.rjust(widths[index]))
            else:
                padded.append(cell.ljust(widths[index]))
        return "  ".join(padded).rstrip()

    separator = ["-" * width for width in widths]
    body = [line(list(headers)), line(separator)]
    body.extend(line(row) for row in rows)
    return "\n".join(body) + "\n"


def render_markdown(headers: list[str], rows: list[list[str]], align: tuple[str, ...]) -> str:
    head = "| " + " | ".join(_markdown_cell(cell) for cell in headers) + " |"
    separators = ["---:" if side == "right" else "---" for side in align]
    rule = "| " + " | ".join(separators) + " |"
    body = ["| " + " | ".join(_markdown_cell(cell) for cell in row) + " |" for row in rows]
    return "\n".join([head, rule, *body]) + "\n"


def format_money(value: Decimal) -> str:
    return f"{_money(value):.8f}"


def format_percent(rate: Decimal) -> str:
    percent = (rate * Decimal(100)).quantize(_PERCENT, rounding=ROUND_HALF_UP)
    return f"{percent:.1f}%"


def format_ratio(value: Decimal | None) -> str:
    if value is None:
        return "inf"
    return f"{value.quantize(_RATIO, rounding=ROUND_HALF_UP):.2f}"


def dumps(payload: object) -> str:
    """JSON with exact decimal numbers, not binary floats."""

    encoded = json.dumps(_prepare(payload), indent=2)
    return _DECIMAL.sub(r"\1", encoded) + "\n"


def _report_cells(row: Row) -> list[str]:
    return [
        row.key,
        str(row.requests),
        str(row.input_tokens),
        str(row.cache_read_tokens),
        str(row.cache_write_tokens),
        str(row.output_tokens),
        format_percent(row.hit_rate),
        format_money(row.cost),
        format_money(row.savings),
    ]


def _report_payload(report: Report) -> dict[str, object]:
    return {
        "by": report.by,
        "currency": report.currency,
        "example_prices": report.example_notice is not None,
        "rows": [_row_payload(row) for row in report.rows],
        "totals": _row_payload(report.totals, include_key=False),
    }


def _row_payload(row: Row, *, include_key: bool = True) -> dict[str, object]:
    payload: dict[str, object] = {
        "requests": row.requests,
        "input_tokens": row.input_tokens,
        "cache_read_tokens": row.cache_read_tokens,
        "cache_write_tokens": row.cache_write_tokens,
        "output_tokens": row.output_tokens,
        "hit_rate": row.hit_rate.quantize(_RATE, rounding=ROUND_HALF_UP),
        "cost_usd": _money(row.cost),
        "savings_usd": _money(row.savings),
    }
    if include_key:
        return {"key": row.key, **payload}
    return payload


def _spike_summary(found: SpikeReport) -> str:
    count = len(found.spikes)
    if count == 0:
        label = "no spikes"
    elif count == 1:
        label = "1 spike"
    else:
        label = f"{count} spikes"
    return (
        f"{label} above {_plain(found.multiple)}x the rolling median "
        f"(window={found.window}, periods={found.periods})"
    )


def _spike_payload(found: SpikeReport, *, example_prices: bool) -> dict[str, object]:
    spikes = []
    for item in found.spikes:
        spikes.append(
            {
                "bucket": item.bucket,
                "spend_usd": _money(item.spend),
                "median_usd": _money(item.median or Decimal(0)),
                "ratio": None
                if item.ratio is None
                else item.ratio.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP),
                "threshold_usd": _money(item.threshold or Decimal(0)),
            }
        )
    return {
        "window": found.window,
        "multiple": found.multiple,
        "periods": found.periods,
        "skipped_without_timestamp": found.skipped_without_timestamp,
        "example_prices": example_prices,
        "spikes": spikes,
    }


def _money(value: Decimal) -> Decimal:
    return value.quantize(_MONEY, rounding=ROUND_HALF_UP)


def _plain(value: Decimal) -> str:
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text


def _markdown_cell(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def _prepare(value: object) -> object:
    if isinstance(value, Decimal):
        return {"__decimal__": format(value, "f")}
    if isinstance(value, dict):
        return {str(key): _prepare(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_prepare(item) for item in value]
    return value
