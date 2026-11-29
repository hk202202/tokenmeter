"""Command-line interface.

``report`` groups spend and prints the prompt-cache hit rate and savings.
``spikes`` flags UTC days or hours whose spend exceeds a rolling median.
``check`` exits 1 when spend is greater than ``--budget``.
"""

from __future__ import annotations

import argparse
import sys
from decimal import Decimal, InvalidOperation

from tokenmeter import __version__
from tokenmeter.budget import evaluate, parse_budget
from tokenmeter.errors import TokenmeterError
from tokenmeter.load import load_logs
from tokenmeter.pricing import PriceTable, load_prices, price_records
from tokenmeter.render import render_check, render_report, render_spikes
from tokenmeter.report import build_report
from tokenmeter.spikes import find_spikes


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return _run(args)
    except TokenmeterError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tokenmeter",
        description=(
            "Turn OpenAI, Anthropic, and Bedrock JSONL usage logs into a cost report. "
            "The built-in pricing table is example data for verification, not live vendor rates."
        ),
    )
    parser.add_argument("--version", action="version", version=f"tokenmeter {__version__}")

    shared = argparse.ArgumentParser(add_help=False)
    shared.add_argument(
        "--prices",
        metavar="FILE",
        help="pricing table JSON (default: built-in EXAMPLE prices)",
    )
    shared.add_argument("logs", nargs="+", help="JSONL usage logs; use - for stdin")

    commands = parser.add_subparsers(dest="command", required=True)
    report = commands.add_parser(
        "report",
        parents=[shared],
        help="cost report grouped by model, feature, or user",
    )
    report.add_argument("--by", choices=("model", "feature", "user"), default="model")
    report.add_argument("--format", choices=("table", "markdown", "json"), default="table")

    spikes = commands.add_parser(
        "spikes",
        parents=[shared],
        help="flag days or hours above a rolling median multiple",
    )
    spikes.add_argument("--window", choices=("day", "hour"), default="day", help="bucket size (default: day)")
    spikes.add_argument(
        "--multiple",
        type=_positive_decimal,
        default=Decimal("3"),
        help="flag spend above this multiple of the previous median (default: 3)",
    )
    spikes.add_argument(
        "--periods",
        type=_positive_int,
        default=None,
        help="previous buckets in the median (default: 7 for day, 24 for hour)",
    )
    spikes.add_argument("--format", choices=("table", "markdown", "json"), default="table")

    check = commands.add_parser(
        "check",
        parents=[shared],
        help="exit 1 when spend exceeds a USD budget",
    )
    check.add_argument("--budget", required=True, help="USD budget; exit 1 when spend is greater")
    check.add_argument("--format", choices=("text", "json"), default="text")
    return parser


def _run(args: argparse.Namespace) -> int:
    table = load_prices(args.prices)
    records = load_logs(list(args.logs))
    priced = price_records(records, table)
    for model in table.unknown_models:
        print(_unknown_warning(model, table), file=sys.stderr)

    if args.command == "report":
        report = build_report(
            priced,
            by=args.by,
            currency=table.currency,
            example_notice=table.example_notice,
        )
        sys.stdout.write(render_report(report, args.format))
        return 0

    if args.command == "spikes":
        periods = args.periods if args.periods is not None else (7 if args.window == "day" else 24)
        found = find_spikes(priced, window=args.window, multiple=args.multiple, periods=periods)
        sys.stdout.write(
            render_spikes(found, args.format, example_prices=table.example_notice is not None)
        )
        return 0

    if args.command == "check":
        result = evaluate(priced, parse_budget(args.budget))
        sys.stdout.write(
            render_check(
                result,
                args.format,
                currency=table.currency,
                example_prices=table.example_notice is not None,
            )
        )
        return 1 if result.over else 0

    raise TokenmeterError(f"unknown command {args.command}")


def _unknown_warning(model: str, table: PriceTable) -> str:
    defaults = table.defaults
    return (
        f"warning: no price for model {model!r}; using defaults "
        f"(input={defaults.input}, output={defaults.output}, "
        f"cache_read={defaults.cache_read}, cache_write={defaults.cache_write} "
        f"{table.currency} per 1M tokens)"
    )


def _positive_decimal(text: str) -> Decimal:
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError(f"invalid number {text!r}") from exc
    if not value.is_finite() or value <= 0:
        raise argparse.ArgumentTypeError("must be > 0")
    return value


def _positive_int(text: str) -> int:
    if not text.isdigit() or int(text) < 1:
        raise argparse.ArgumentTypeError("must be an integer >= 1")
    return int(text)
