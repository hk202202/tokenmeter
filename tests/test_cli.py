"""CLI commands, exit codes, and stdout/stderr split."""

from __future__ import annotations

import json

import pytest

from tokenmeter import __version__
from tokenmeter.cli import main

from conftest import ROOT, write_jsonl


WORKED = {
    "provider": "openai",
    "model": "gpt-4o-mini",
    "timestamp": "2026-03-01T00:00:00Z",
    "feature": "demo",
    "user": "ada",
    "usage": {
        "prompt_tokens": 1500,
        "completion_tokens": 200,
        "prompt_tokens_details": {"cached_tokens": 500},
    },
}


def test_report_table_markdown_and_json(tmp_path, capsys):
    path = tmp_path / "worked.jsonl"
    write_jsonl(path, [WORKED])
    assert main(["report", str(path), "--by", "feature"]) == 0
    table = capsys.readouterr().out
    assert "demo" in table
    assert "0.00030750" in table
    assert "33.3%" in table
    assert "example prices" in table

    assert main(["report", str(path), "--format", "markdown", "--by", "user"]) == 0
    assert "| user |" in capsys.readouterr().out

    assert main(["report", str(path), "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["example_prices"] is True
    assert payload["rows"][0]["key"] == "gpt-4o-mini"
    assert payload["totals"]["cost_usd"] == pytest.approx(0.0003075)
    assert payload["totals"]["savings_usd"] == pytest.approx(0.0000375)
    assert payload["totals"]["hit_rate"] == pytest.approx(1 / 3, abs=1e-6)


def test_check_exit_codes(tmp_path, capsys):
    prices = tmp_path / "prices.json"
    prices.write_text(
        '{"defaults": {"input": 1, "output": 0}, "models": {"m": {"input": 1, "output": 0}}}\n',
        encoding="utf-8",
    )
    log = tmp_path / "log.jsonl"
    write_jsonl(
        log,
        [{"provider": "openai", "model": "m", "timestamp": "2026-03-01T00:00:00Z", "input_tokens": 1000000}],
    )
    args = ["check", str(log), "--prices", str(prices)]
    assert main([*args, "--budget", "1"]) == 0
    assert "status=ok" in capsys.readouterr().out
    assert main([*args, "--budget", "1.0"]) == 0
    capsys.readouterr()
    assert main([*args, "--budget", "0.5"]) == 1
    assert "status=over" in capsys.readouterr().out
    assert main([*args, "--budget", "-5"]) == 2
    assert "budget must be >= 0" in capsys.readouterr().err
    assert main([*args, "--budget", "lots"]) == 2


def test_spikes_version_and_missing_file(tmp_path, capsys):
    log = tmp_path / "days.jsonl"
    rows = []
    for day in range(1, 8):
        rows.append(
            {
                "provider": "openai",
                "model": "gpt-4o-mini",
                "timestamp": f"2026-04-{day:02d}T12:00:00Z",
                "usage": {"prompt_tokens": 1000, "completion_tokens": 0, "prompt_tokens_details": {"cached_tokens": 0}},
            }
        )
    rows.append(
        {
            "provider": "openai",
            "model": "gpt-4o-mini",
            "timestamp": "2026-04-08T12:00:00Z",
            "usage": {"prompt_tokens": 100000, "completion_tokens": 0, "prompt_tokens_details": {"cached_tokens": 0}},
        }
    )
    write_jsonl(log, rows)
    assert main(["spikes", str(log), "--window", "day", "--multiple", "3", "--periods", "7"]) == 0
    output = capsys.readouterr().out
    assert "2026-04-08" in output
    assert "1 spike above 3x" in output

    with pytest.raises(SystemExit) as caught:
        main(["--version"])
    assert caught.value.code == 0
    assert capsys.readouterr().out.strip() == f"tokenmeter {__version__}"

    missing = tmp_path / "missing.jsonl"
    assert main(["report", str(missing)]) == 2
    assert "cannot read" in capsys.readouterr().err


def test_unknown_model_warning_stays_off_stdout(tmp_path, capsys):
    path = tmp_path / "unknown.jsonl"
    write_jsonl(
        path,
        [{"provider": "openai", "model": "no-such", "usage": {"prompt_tokens": 10, "completion_tokens": 1}}],
    )
    assert main(["report", str(path), "--format", "json"]) == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["rows"][0]["key"] == "no-such"
    assert "no price for model" in captured.err
    assert "warning" not in captured.out


def test_package_metadata():
    text = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert f'version = "{__version__}"' in text
    assert 'tokenmeter = "tokenmeter.cli:main"' in text
    assert 'requires-python = ">=3.9"' in text
    assert "pytest" not in (ROOT / "pyproject.toml").read_text(encoding="utf-8").split("[project.optional-dependencies]")[0]
