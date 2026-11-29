"""Normalize Anthropic Messages API usage logs.

Anthropic token counts are already exclusive. ``input_tokens`` does not
include ``cache_read_input_tokens`` or ``cache_creation_input_tokens``.
Cache creation is stored as ``cache_write_tokens``.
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
    usage_block,
)

_USAGE_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
)


def parse_anthropic(obj: Mapping[str, object]) -> UsageRecord:
    model = require_model(obj, "model")
    usage = usage_block(obj)
    if not any(name in usage for name in _USAGE_FIELDS):
        raise ParseError("Anthropic record has no usage fields")
    return UsageRecord(
        provider="anthropic",
        model=model,
        timestamp=extract_timestamp(obj),
        input_tokens=optional_tokens(usage, ("input_tokens",)),
        output_tokens=optional_tokens(usage, ("output_tokens",)),
        cache_read_tokens=optional_tokens(usage, ("cache_read_input_tokens", "cache_read_tokens")),
        cache_write_tokens=optional_tokens(usage, ("cache_creation_input_tokens", "cache_write_tokens")),
        feature=extract_tag(obj, "feature"),
        user=extract_tag(obj, "user"),
    )
