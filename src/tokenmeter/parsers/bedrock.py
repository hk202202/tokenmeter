"""Normalize Amazon Bedrock invocation logs.

``inputTokens`` / ``inputTokenCount`` are treated as uncached input.
``cacheRead*`` and ``cacheWrite*`` are added beside them, matching the
Converse usage object. Lookup order is ``usage``, then top-level counts,
then ``input`` / ``output`` blocks, then ``amazon-bedrock-invocationMetrics``.

If a log already folds cache reads into ``inputTokens`` and also sends
``cacheReadInputTokens``, those reads would be billed twice. Split them
before loading.
"""

from __future__ import annotations

from typing import Mapping

from tokenmeter.errors import ParseError
from tokenmeter.models import UsageRecord
from tokenmeter.parsers.common import extract_tag, extract_timestamp, first_token, require_model


def parse_bedrock(obj: Mapping[str, object]) -> UsageRecord:
    model = require_model(obj, "model", "modelId", "model_id")
    usage = obj.get("usage") if isinstance(obj.get("usage"), dict) else {}
    metrics = obj.get("amazon-bedrock-invocationMetrics")
    metrics = metrics if isinstance(metrics, dict) else {}
    input_block = obj.get("input") if isinstance(obj.get("input"), dict) else {}
    output_block = obj.get("output") if isinstance(obj.get("output"), dict) else {}

    containers: list[Mapping[str, object]] = [usage, obj, input_block, output_block, metrics]
    input_tokens, saw_input = first_token(
        [(c, key) for c in containers for key in ("inputTokens", "input_tokens", "inputTokenCount")]
    )
    output_tokens, saw_output = first_token(
        [(c, key) for c in containers for key in ("outputTokens", "output_tokens", "outputTokenCount")]
    )
    cache_read, saw_read = first_token(
        [
            (c, key)
            for c in containers
            for key in ("cacheReadInputTokens", "cache_read_tokens", "cacheReadInputTokenCount")
        ]
    )
    cache_write, saw_write = first_token(
        [
            (c, key)
            for c in containers
            for key in ("cacheWriteInputTokens", "cache_write_tokens", "cacheWriteInputTokenCount")
        ]
    )
    if not (saw_input or saw_output or saw_read or saw_write):
        raise ParseError("Bedrock record has no usage fields")
    return UsageRecord(
        provider="bedrock",
        model=model,
        timestamp=extract_timestamp(obj),
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cache_read_tokens=cache_read,
        cache_write_tokens=cache_write,
        feature=extract_tag(obj, "feature"),
        user=extract_tag(obj, "user"),
    )
