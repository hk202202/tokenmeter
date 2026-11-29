"""Provider parsers normalize usage into exclusive token counts."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from tokenmeter.errors import ParseError
from tokenmeter.parsers.anthropic import parse_anthropic
from tokenmeter.parsers.bedrock import parse_bedrock
from tokenmeter.parsers.openai import parse_openai


def test_openai_chat_completion_subtracts_cached_tokens():
    record = parse_openai(
        {
            "model": "gpt-4o-mini",
            "created": 1710000000,
            "usage": {
                "prompt_tokens": 1000,
                "completion_tokens": 200,
                "prompt_tokens_details": {"cached_tokens": 400},
            },
        }
    )
    assert record.provider == "openai"
    assert record.input_tokens == 600
    assert record.cache_read_tokens == 400
    assert record.cache_write_tokens == 0
    assert record.output_tokens == 200
    assert record.timestamp == datetime.fromtimestamp(1710000000, tz=timezone.utc)


def test_openai_responses_api_includes_cache_in_input_tokens():
    record = parse_openai(
        {
            "model": "gpt-4o-mini",
            "object": "response",
            "usage": {
                "input_tokens": 1000,
                "output_tokens": 10,
                "input_tokens_details": {"cached_tokens": 250},
            },
        }
    )
    assert record.input_tokens == 750
    assert record.cache_read_tokens == 250
    assert record.output_tokens == 10


def test_openai_top_level_fields_tags_and_unix_time():
    record = parse_openai(
        {
            "model": "gpt-4o-mini",
            "timestamp": "2026-03-01T00:00:00Z",
            "feature": "search",
            "user": "ada",
            "prompt_tokens": 100,
            "completion_tokens": 5,
            "cached_tokens": 40,
        }
    )
    assert record.input_tokens == 60
    assert record.cache_read_tokens == 40
    assert record.output_tokens == 5
    assert record.feature == "search"
    assert record.user == "ada"
    assert record.timestamp == datetime(2026, 3, 1, tzinfo=timezone.utc)


def test_openai_normalized_cache_read_stays_exclusive():
    record = parse_openai(
        {
            "model": "gpt-4o-mini",
            "input_tokens": 60,
            "cache_read_tokens": 40,
            "output_tokens": 5,
        }
    )
    assert record.input_tokens == 60
    assert record.cache_read_tokens == 40
    assert record.output_tokens == 5


def test_openai_rejects_cached_tokens_above_prompt():
    with pytest.raises(ParseError, match="exceed"):
        parse_openai(
            {
                "model": "gpt-4o-mini",
                "usage": {"prompt_tokens": 10, "completion_tokens": 1, "cached_tokens": 11},
            }
        )


def test_anthropic_keeps_cache_read_and_write_separate():
    record = parse_anthropic(
        {
            "model": "claude-3-5-sonnet",
            "usage": {
                "input_tokens": 10,
                "output_tokens": 4,
                "cache_read_input_tokens": 30,
                "cache_creation_input_tokens": 7,
            },
        }
    )
    assert record.provider == "anthropic"
    assert record.input_tokens == 10
    assert record.cache_read_tokens == 30
    assert record.cache_write_tokens == 7
    assert record.output_tokens == 4
    assert record.prompt_tokens == 47


def test_anthropic_metadata_user_id_and_zulu_time():
    record = parse_anthropic(
        {
            "model": "claude-3-5-haiku",
            "timestamp": "2026-03-01T12:30:00Z",
            "metadata": {"feature": "search"},
            "user_id": 42,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
    )
    assert record.feature == "search"
    assert record.user == "42"
    assert record.timestamp is not None
    assert record.timestamp.tzinfo is not None
    assert record.timestamp.hour == 12


def test_anthropic_requires_usage():
    with pytest.raises(ParseError, match="no usage"):
        parse_anthropic({"model": "claude-3-5-haiku"})


def test_bedrock_converse_usage():
    record = parse_bedrock(
        {
            "modelId": "amazon.nova-micro-v1:0",
            "usage": {
                "inputTokens": 10,
                "outputTokens": 4,
                "cacheReadInputTokens": 6,
                "cacheWriteInputTokens": 2,
            },
        }
    )
    assert record.provider == "bedrock"
    assert record.model == "amazon.nova-micro-v1:0"
    assert record.input_tokens == 10
    assert record.output_tokens == 4
    assert record.cache_read_tokens == 6
    assert record.cache_write_tokens == 2


def test_bedrock_flat_token_counts():
    record = parse_bedrock(
        {
            "modelId": "amazon.nova-micro-v1:0",
            "inputTokenCount": 8,
            "outputTokenCount": 1,
            "cacheReadInputTokenCount": 3,
            "cacheWriteInputTokenCount": 0,
        }
    )
    assert record.input_tokens == 8
    assert record.output_tokens == 1
    assert record.cache_read_tokens == 3
    assert record.cache_write_tokens == 0


def test_bedrock_nested_invocation_blocks():
    record = parse_bedrock(
        {
            "modelId": "amazon.nova-lite-v1:0",
            "feature": "classify",
            "input": {
                "inputTokenCount": 80,
                "cacheReadInputTokenCount": 20,
                "cacheWriteInputTokenCount": 5,
            },
            "output": {"outputTokenCount": 4},
        }
    )
    assert record.input_tokens == 80
    assert record.cache_read_tokens == 20
    assert record.cache_write_tokens == 5
    assert record.output_tokens == 4
    assert record.feature == "classify"


def test_bedrock_epoch_milliseconds():
    record = parse_bedrock(
        {
            "modelId": "amazon.nova-micro-v1:0",
            "timestamp": 1710000000000,
            "inputTokenCount": 1,
        }
    )
    assert record.timestamp == datetime.fromtimestamp(1710000000, tz=timezone.utc)
