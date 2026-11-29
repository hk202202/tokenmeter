"""Normalize OpenAI chat-completions and responses usage logs.

OpenAI reports an inclusive input total: ``prompt_tokens`` (chat completions)
and ``input_tokens`` (responses) already contain cached prompt tokens. Those
cached tokens are subtracted so :class:`UsageRecord` stays exclusive.

A normalized record that already uses ``cache_read_tokens`` is left exclusive.
The shorthand ``cached_tokens`` next to ``input_tokens`` is treated as inclusive,
matching OpenAI's own field name.
"""

from __future__ import annotations

from typing import Mapping

from tokenmeter.errors import ParseError
from tokenmeter.models import UsageRecord
from tokenmeter.parsers.common import (
    extract_tag,
    extract_timestamp,
    optional_tokens,
    require_model,
    split_inclusive,
    usage_block,
)


def parse_openai(obj: Mapping[str, object]) -> UsageRecord:
    model = require_model(obj, "model")
    usage = usage_block(obj)
    input_tokens, cache_read, cache_write, output_tokens = _tokens(usage)
    return UsageRecord(
        provider="openai",
        model=model,
        timestamp=extract_timestamp(obj),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
        feature=extract_tag(obj, "feature"),
        user=extract_tag(obj, "user"),
    )


def _tokens(usage: Mapping[str, object]) -> tuple[int, int, int, int]:
    details = ("prompt_tokens_details", "input_tokens_details")
    if "prompt_tokens" in usage:
        total = optional_tokens(usage, ("prompt_tokens",))
        cached = _detail_cached(usage, details)
        uncached, cached = split_inclusive(total, cached, "prompt_tokens")
        output = optional_tokens(usage, ("completion_tokens", "output_tokens"))
        cache_write = optional_tokens(usage, ("cache_write_tokens",))
        return uncached, cached, cache_write, output

    if any(name in usage for name in details):
        if "input_tokens" not in usage:
            raise ParseError("OpenAI usage has cache details but no input_tokens")
        total = optional_tokens(usage, ("input_tokens",))
        cached = _detail_cached(usage, details)
        uncached, cached = split_inclusive(total, cached, "input_tokens")
        output = optional_tokens(usage, ("output_tokens", "completion_tokens"))
        cache_write = optional_tokens(usage, ("cache_write_tokens",))
        return uncached, cached, cache_write, output

    known = ("input_tokens", "output_tokens", "completion_tokens", "cache_read_tokens", "cached_tokens")
    if not any(name in usage for name in known):
        raise ParseError("OpenAI record has no usage fields")

    output = optional_tokens(usage, ("output_tokens", "completion_tokens"))
    cache_write = optional_tokens(usage, ("cache_write_tokens",))
    if "cached_tokens" in usage and "cache_read_tokens" not in usage and "input_tokens" in usage:
        total = optional_tokens(usage, ("input_tokens",))
        cached = optional_tokens(usage, ("cached_tokens",))
        uncached, cached = split_inclusive(total, cached, "input_tokens")
        return uncached, cached, cache_write, output

    return (
        optional_tokens(usage, ("input_tokens",)),
        optional_tokens(usage, ("cache_read_tokens",)),
        cache_write,
        output,
    )


def _detail_cached(usage: Mapping[str, object], detail_names: tuple[str, ...]) -> int:
    for name in detail_names:
        details = usage.get(name)
        if isinstance(details, dict) and details.get("cached_tokens") is not None:
            return optional_tokens(details, ("cached_tokens",))
    return optional_tokens(usage, ("cached_tokens", "cache_read_tokens"))
