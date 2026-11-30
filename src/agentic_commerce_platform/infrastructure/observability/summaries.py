"""Small, privacy-conscious summaries for execution traces and logs."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Any

from pydantic import BaseModel

__all__ = ["summarize_payload"]

_SENSITIVE_KEYS = {
    "api_key",
    "apikey",
    "authorization",
    "password",
    "secret",
    "token",
    "access_token",
    "refresh_token",
    "llm_api_key",
    "redis_url",
    "database_url",
}
_MAX_STRING = 300
_MAX_ITEMS = 8


def summarize_payload(value: Any, *, depth: int = 0) -> Any:
    """Convert arbitrary values into bounded, redacted trace-safe summaries."""
    if depth > 4:
        return "[depth-limit]"
    if isinstance(value, BaseModel):
        return summarize_payload(value.model_dump(mode="json"), depth=depth + 1)
    if isinstance(value, dict):
        summarized: dict[str, Any] = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= _MAX_ITEMS:
                summarized["_truncated"] = True
                break
            key_text = str(key)
            if key_text.lower() in _SENSITIVE_KEYS:
                summarized[key_text] = "[REDACTED]"
            else:
                summarized[key_text] = summarize_payload(item, depth=depth + 1)
        return summarized
    if isinstance(value, (list, tuple, set)):
        items = list(value)
        summarized_items = [
            summarize_payload(item, depth=depth + 1) for item in items[:_MAX_ITEMS]
        ]
        if len(items) > _MAX_ITEMS:
            summarized_items.append(f"[{len(items) - _MAX_ITEMS} more items]")
        return summarized_items
    if isinstance(value, str):
        if len(value) > _MAX_STRING:
            return f"{value[:_MAX_STRING - 3]}..."
        return value
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return summarize_payload(str(value), depth=depth + 1)
