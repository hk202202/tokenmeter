"""Provider-neutral usage records."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class UsageRecord:
    """One logged model call.

    Token counts are exclusive. ``input_tokens`` does not include
    ``cache_read_tokens`` or ``cache_write_tokens``. Parsers that see an
    inclusive provider total (OpenAI ``prompt_tokens``) subtract the cache
    read before building the record.
    """

    provider: str
    model: str
    timestamp: datetime | None
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cache_write_tokens: int
    feature: str | None = None
    user: str | None = None

    @property
    def prompt_tokens(self) -> int:
        """Uncached input plus cache reads and cache writes."""

        return self.input_tokens + self.cache_read_tokens + self.cache_write_tokens
