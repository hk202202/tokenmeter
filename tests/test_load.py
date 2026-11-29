"""JSONL loading, provider detection, and line numbers."""

from __future__ import annotations

import json
import sys
from io import StringIO

import pytest

from tokenmeter.errors import ParseError, TokenmeterError
from tokenmeter.load import load_logs

from conftest import write_jsonl


def test_mixed_jsonl_autodetects_providers(tmp_path):
    path = tmp_path / "mixed.jsonl"
    write_jsonl(
        path,
        [
            {
                "model": "gpt-4o-mini",
                "object": "chat.completion",
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 2,
                    "prompt_tokens_details": {"cached_tokens": 3},
                },
            },
            {
                "type": "message",
                "model": "claude-3-5-haiku",
                "usage": {
                    "input_tokens": 4,
                    "output_tokens": 1,
                    "cache_read_input_tokens": 5,
                    "cache_creation_input_tokens": 2,
                },
            },
            {"modelId": "amazon.nova-micro-v1:0", "inputTokenCount": 8, "outputTokenCount": 1},
        ],
    )
    records = load_logs([str(path)])
    assert [record.provider for record in records] == ["openai", "anthropic", "bedrock"]
    assert records[0].input_tokens == 7
    assert records[0].cache_read_tokens == 3
    assert records[1].cache_write_tokens == 2
    assert records[2].input_tokens == 8


def test_blank_lines_and_invalid_json_line_numbers(tmp_path):
    valid = tmp_path / "valid.jsonl"
    valid.write_text(
        "\n\n"
        + json.dumps(
            {"provider": "anthropic", "model": "claude-3-5-haiku", "usage": {"input_tokens": 2, "output_tokens": 1}}
        )
        + "\n",
        encoding="utf-8",
    )
    assert len(load_logs([str(valid)])) == 1

    broken = tmp_path / "broken.jsonl"
    broken.write_text('\n{"model":\n', encoding="utf-8")
    with pytest.raises(ParseError, match=rf"{broken}:2:") as caught:
        load_logs([str(broken)])
    assert "invalid JSON" in str(caught.value)


def test_explicit_provider_beats_model_id(tmp_path):
    path = tmp_path / "override.jsonl"
    write_jsonl(
        path,
        [
            {
                "provider": "openai",
                "modelId": "amazon.nova-micro-v1:0",
                "model": "gpt-4o-mini",
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 1,
                    "prompt_tokens_details": {"cached_tokens": 4},
                },
            }
        ],
    )
    record = load_logs([str(path)])[0]
    assert record.provider == "openai"
    assert record.model == "gpt-4o-mini"
    assert record.input_tokens == 6
    assert record.cache_read_tokens == 4


def test_rejects_non_object_bool_negative_and_unknown_provider(tmp_path):
    array_log = tmp_path / "array.jsonl"
    array_log.write_text("[1, 2]\n", encoding="utf-8")
    with pytest.raises(ParseError, match="JSON object"):
        load_logs([str(array_log)])

    bool_log = tmp_path / "bool.jsonl"
    bool_log.write_text(
        json.dumps({"provider": "openai", "model": "gpt-4o-mini", "usage": {"prompt_tokens": True, "completion_tokens": 1}})
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(ParseError, match="prompt_tokens"):
        load_logs([str(bool_log)])

    negative = tmp_path / "negative.jsonl"
    write_jsonl(
        negative,
        [{"provider": "openai", "model": "gpt-4o-mini", "usage": {"prompt_tokens": -1, "completion_tokens": 1}}],
    )
    with pytest.raises(ParseError, match="non-negative"):
        load_logs([str(negative)])

    unknown = tmp_path / "unknown.jsonl"
    write_jsonl(unknown, [{"provider": "azure", "model": "x", "input_tokens": 1}])
    with pytest.raises(ParseError, match="unknown provider"):
        load_logs([str(unknown)])

    missing = tmp_path / "missing-usage.jsonl"
    write_jsonl(missing, [{"provider": "anthropic", "model": "claude-3-5-haiku"}])
    with pytest.raises(ParseError, match=rf"{missing}:1:.*no usage"):
        load_logs([str(missing)])


def test_load_reads_stdin_once(monkeypatch):
    line = json.dumps(
        {
            "provider": "anthropic",
            "model": "claude-3-5-haiku",
            "usage": {"input_tokens": 3, "output_tokens": 1},
        }
    )
    monkeypatch.setattr(sys, "stdin", StringIO(line + "\n\n"))
    records = load_logs(["-"])
    assert len(records) == 1
    assert records[0].input_tokens == 3
    assert records[0].provider == "anthropic"
    with pytest.raises(TokenmeterError, match="stdin"):
        load_logs(["-", "-"])
