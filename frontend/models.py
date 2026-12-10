"""Small frontend-facing contracts.

The frontend deliberately does not import backend Agent/Repository classes. It
uses plain dictionaries from the HTTP API and only keeps a structured error
object locally.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

__all__ = ["ApiError", "SENSITIVE_KEYS"]


SENSITIVE_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "authorization",
        "cookie",
        "password",
        "secret",
        "token",
        "access_token",
        "refresh_token",
    }
)


@dataclass
class ApiError(Exception):
    """Friendly API failure; never carries request headers or credentials."""

    message: str
    code: str = "api_error"
    status_code: int | None = None
    details: Any = None

    def __str__(self) -> str:
        prefix = f"{self.status_code} {self.code}" if self.status_code else self.code
        return f"{prefix}: {self.message}"
