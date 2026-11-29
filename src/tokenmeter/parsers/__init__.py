"""Provider parsers. Each one returns an exclusive :class:`UsageRecord`."""

from tokenmeter.parsers.anthropic import parse_anthropic
from tokenmeter.parsers.bedrock import parse_bedrock
from tokenmeter.parsers.openai import parse_openai

PARSERS = {
    "openai": parse_openai,
    "anthropic": parse_anthropic,
    "bedrock": parse_bedrock,
}

__all__ = ["PARSERS", "parse_anthropic", "parse_bedrock", "parse_openai"]
