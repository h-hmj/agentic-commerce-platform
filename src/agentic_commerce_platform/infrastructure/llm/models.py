"""Structured LLM messages and tool-call protocol models."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import Field

from agentic_commerce_platform.domain.models import PlatformModel

__all__ = ["LLMCompletion", "LLMMessage", "LLMToolCall"]

LLMRole = Literal["system", "user", "assistant", "tool"]


class LLMMessage(PlatformModel):
    """One OpenAI-compatible chat message."""

    role: LLMRole
    content: str | None = Field(default=None, max_length=12000)
    name: str | None = Field(default=None, max_length=100)
    tool_call_id: str | None = Field(default=None, max_length=128)


class LLMToolCall(PlatformModel):
    """A provider-requested tool call with already-parsed JSON arguments."""

    call_id: str = Field(min_length=1, max_length=128)
    name: str = Field(min_length=1, max_length=100)
    arguments: dict[str, Any] = Field(default_factory=dict)


class LLMCompletion(PlatformModel):
    """Normalized completion result shared by mock and real providers."""

    content: str | None = Field(default=None, max_length=12000)
    tool_calls: list[LLMToolCall] = Field(default_factory=list, max_length=10)
    finish_reason: str | None = Field(default=None, max_length=64)
    provider: str = Field(default="mock", min_length=1, max_length=64)
    model: str | None = Field(default=None, max_length=100)
    usage: dict[str, Any] = Field(default_factory=dict)
    retry_count: int = Field(default=0, ge=0, le=10)
