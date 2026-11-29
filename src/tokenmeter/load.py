"""Read JSONL usage logs and normalize every record."""

from __future__ import annotations

import json
import sys
from typing import Mapping, TextIO

from tokenmeter.errors import ParseError, TokenmeterError
from tokenmeter.models import UsageRecord
from tokenmeter.parsers import PARSERS

_OPENAI_KEYS = {
    "prompt_tokens",
    "completion_tokens",
    "prompt_tokens_details",
    "input_tokens_details",
}
_BEDROCK_KEYS = {
    "modelId",
    "model_id",
    "inputTokens",
    "outputTokens",
    "inputTokenCount",
    "outputTokenCount",
    "cacheReadInputTokens",
    "cacheWriteInputTokens",
    "cacheReadInputTokenCount",
    "cacheWriteInputTokenCount",
    "amazon-bedrock-invocationMetrics",
}
_ANTHROPIC_KEYS = {
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
}


def load_logs(paths: list[str]) -> list[UsageRecord]:
    """Load every JSONL path. ``-`` reads standard input once."""

    if paths.count("-") > 1:
        raise TokenmeterError("stdin (-) can only be read once")
    records: list[UsageRecord] = []
    for path in paths:
        records.extend(_load_path(path))
    return records


def parse_line(obj: Mapping[str, object]) -> UsageRecord:
    """Detect the provider and normalize one JSON object."""

    provider = detect_provider(obj)
    parser = PARSERS.get(provider)
    if parser is None:
        known = ", ".join(sorted(PARSERS))
        raise ParseError(f"unknown provider {provider!r} (expected {known})")
    return parser(obj)


def detect_provider(obj: Mapping[str, object]) -> str:
    """Use an explicit provider, otherwise sniff the usage shape."""

    explicit = obj.get("provider")
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip().lower()

    usage = obj.get("usage") if isinstance(obj.get("usage"), dict) else {}
    keys = set(obj) | set(usage)
    kind = obj.get("object")
    if kind in {"chat.completion", "chat.completion.chunk", "response"} or keys & _OPENAI_KEYS:
        return "openai"
    if keys & _BEDROCK_KEYS:
        return "bedrock"
    nested_input = obj.get("input")
    if isinstance(nested_input, dict) and "inputTokenCount" in nested_input:
        return "bedrock"
    if obj.get("type") == "message" and "usage" in obj:
        return "anthropic"
    if keys & _ANTHROPIC_KEYS:
        return "anthropic"
    raise ParseError("cannot detect provider; set provider to openai, anthropic, or bedrock")


def _load_path(path: str) -> list[UsageRecord]:
    if path == "-":
        return _load_stream(sys.stdin, path="-")
    try:
        with open(path, encoding="utf-8") as handle:
            return _load_stream(handle, path=path)
    except UnicodeDecodeError as exc:
        raise TokenmeterError(f"cannot read {path}: not utf-8") from exc
    except OSError as exc:
        message = exc.strerror or str(exc)
        raise TokenmeterError(f"cannot read {path}: {message}") from exc


def _load_stream(handle: TextIO, path: str) -> list[UsageRecord]:
    records: list[UsageRecord] = []
    for lineno, raw in enumerate(handle, start=1):
        if not raw.strip():
            continue
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ParseError(f"invalid JSON ({exc.msg})", path=path, line=lineno) from exc
        if not isinstance(payload, dict):
            raise ParseError("expected a JSON object", path=path, line=lineno)
        try:
            records.append(parse_line(payload))
        except ParseError as exc:
            if exc.line is None:
                raise ParseError(str(exc), path=path, line=lineno) from exc
            raise
    return records
