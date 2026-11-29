"""Shared parsing helpers for provider logs."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Mapping

from tokenmeter.errors import ParseError

TOKEN_KEYS = (
    "prompt_tokens",
    "completion_tokens",
    "input_tokens",
    "output_tokens",
    "cached_tokens",
    "cache_read_tokens",
    "cache_write_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
    "prompt_tokens_details",
    "input_tokens_details",
    "inputTokens",
    "outputTokens",
    "cacheReadInputTokens",
    "cacheWriteInputTokens",
    "inputTokenCount",
    "outputTokenCount",
    "cacheReadInputTokenCount",
    "cacheWriteInputTokenCount",
)


def as_tokens(value: object, field: str) -> int:
    """Return a non-negative token count, rejecting bools and fractions."""

    if isinstance(value, bool) or isinstance(value, float) or not isinstance(value, int):
        raise ParseError(f"{field} must be a non-negative integer")
    if value < 0:
        raise ParseError(f"{field} must be a non-negative integer")
    return value


def optional_tokens(usage: Mapping[str, object], names: tuple[str, ...]) -> int:
    """First present token field, or zero when every name is absent."""

    for name in names:
        if name in usage and usage[name] is not None:
            return as_tokens(usage[name], name)
    return 0


def first_token(sources: list[tuple[Mapping[str, object], str]]) -> tuple[int, bool]:
    """First present token field across several objects.

    Returns the count and whether any field was present. A present zero is
    kept; later fallbacks are not consulted.
    """

    for container, key in sources:
        if key in container and container[key] is not None:
            return as_tokens(container[key], key), True
    return 0, False


def usage_block(obj: Mapping[str, object]) -> dict[str, object]:
    """Token fields from the record, with a nested ``usage`` object winning."""

    merged: dict[str, object] = {}
    for key in TOKEN_KEYS:
        if key in obj:
            merged[key] = obj[key]
    usage = obj.get("usage")
    if isinstance(usage, dict):
        merged.update(usage)
    return merged


def require_model(obj: Mapping[str, object], *names: str) -> str:
    for name in names:
        value = obj.get(name)
        if isinstance(value, str) and value.strip():
            return value.strip()
    label = names[0] if names else "model"
    raise ParseError(f"missing {label}")


def extract_tag(obj: Mapping[str, object], name: str) -> str | None:
    """Feature or user tag from the record, its metadata, or its tags."""

    candidates: list[object] = []
    if name in obj:
        candidates.append(obj[name])
    metadata = obj.get("metadata")
    if isinstance(metadata, dict) and name in metadata:
        candidates.append(metadata[name])
    tags = obj.get("tags")
    if isinstance(tags, dict) and name in tags:
        candidates.append(tags[name])
    if name == "user" and "user_id" in obj:
        candidates.append(obj["user_id"])
    for value in candidates:
        if isinstance(value, bool) or not isinstance(value, (str, int)):
            continue
        text = str(value).strip()
        if text:
            return text
    return None


def extract_timestamp(obj: Mapping[str, object]) -> datetime | None:
    for key in ("timestamp", "created_at", "time", "created"):
        if key in obj and obj[key] is not None:
            return parse_timestamp(obj[key])
    return None


def parse_timestamp(value: object) -> datetime:
    """Parse ISO-8601 text or unix seconds/milliseconds into aware UTC."""

    if isinstance(value, bool) or value is None:
        raise ParseError(f"invalid timestamp: {value!r}")
    if isinstance(value, (int, float)):
        seconds = float(value)
        if abs(seconds) > 10_000_000_000:
            seconds /= 1000.0
        try:
            return datetime.fromtimestamp(seconds, tz=timezone.utc)
        except (OverflowError, OSError, ValueError) as exc:
            raise ParseError(f"invalid timestamp: {value!r}") from exc
    if isinstance(value, str):
        text = value.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.fromisoformat(text)
        except ValueError as exc:
            raise ParseError(f"invalid timestamp: {value!r}") from exc
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed.astimezone(timezone.utc)
    raise ParseError(f"invalid timestamp: {value!r}")


def split_inclusive(total: int, cached: int, field: str) -> tuple[int, int]:
    """Split an inclusive input total into uncached input and cache reads."""

    if cached > total:
        raise ParseError(f"cached tokens ({cached}) exceed {field} ({total})")
    return total - cached, cached
