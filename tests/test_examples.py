"""Shipped logs stay aligned with the documented costs and the README demo."""

from __future__ import annotations

from decimal import Decimal

from tokenmeter.cli import main
from tokenmeter.load import load_logs
from tokenmeter.pricing import load_prices, price_record, price_records
from tokenmeter.spikes import find_spikes

from conftest import EXAMPLES, ROOT


def _demo_block(name: str) -> str:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    marker = f"<!-- demo:{name} -->\n```text\n"
    start = readme.index(marker) + len(marker)
    end = readme.index("\n```", start)
    return readme[start:end] + "\n"


def test_example_logs_and_worked_cost():
    records = []
    for name in ("openai.jsonl", "anthropic.jsonl", "bedrock.jsonl"):
        records.extend(load_logs([str(EXAMPLES / name)]))
    assert {record.provider for record in records} == {"openai", "anthropic", "bedrock"}

    worked = load_logs([str(EXAMPLES / "worked.jsonl")])
    assert len(worked) == 1
    assert price_record(worked[0], load_prices()).cost == Decimal("0.0003075")

    openai = [record for record in records if record.provider == "openai"]
    found = find_spikes(
        price_records(openai, load_prices()),
        window="day",
        multiple=Decimal("3"),
        periods=7,
    )
    assert [item.bucket for item in found.spikes] == ["2026-03-08"]
    assert found.spikes[0].ratio == Decimal("100")

    sonnet = next(record for record in records if record.model.startswith("anthropic.claude"))
    priced = price_record(sonnet, load_prices())
    assert priced.price.rate_key == "claude-3-5-sonnet"
    assert priced.price.input == Decimal("3")


def test_readme_demos_match_cli(capsys):
    openai = str(EXAMPLES / "openai.jsonl")
    anthropic = str(EXAMPLES / "anthropic.jsonl")
    bedrock = str(EXAMPLES / "bedrock.jsonl")
    worked = str(EXAMPLES / "worked.jsonl")
    demos = [
        ("worked", ["report", worked, "--by", "model"], 0),
        ("worked-json", ["report", worked, "--format", "json"], 0),
        ("model", ["report", openai, anthropic, bedrock, "--by", "model"], 0),
        ("feature", ["report", openai, anthropic, bedrock, "--by", "feature", "--format", "markdown"], 0),
        ("spikes", ["spikes", openai, "--window", "day", "--multiple", "3"], 0),
        ("check-ok", ["check", openai, anthropic, bedrock, "--budget", "1"], 0),
        ("check-over", ["check", openai, anthropic, bedrock, "--budget", "0.10"], 1),
    ]
    for name, args, code in demos:
        assert main(args) == code
        assert capsys.readouterr().out == _demo_block(name)
