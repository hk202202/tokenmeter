"""Errors raised for bad logs, prices, or arguments."""

from __future__ import annotations


class TokenmeterError(Exception):
    """A log, price table, or argument tokenmeter cannot use."""


class ParseError(TokenmeterError):
    """One JSONL record could not be normalized."""

    def __init__(self, message: str, *, path: str | None = None, line: int | None = None) -> None:
        self.path = path
        self.line = line
        location = ""
        if path:
            location = path
        if line is not None:
            location = f"{location}:{line}" if location else str(line)
        super().__init__(f"{location}: {message}" if location else message)


class PriceError(TokenmeterError):
    """The pricing table is missing a required field or has a bad value."""
