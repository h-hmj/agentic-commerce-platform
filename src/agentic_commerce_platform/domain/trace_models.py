"""Bounded agent and tool execution trace value models."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import Field

from agentic_commerce_platform.domain.models import PlatformModel

__all__ = ["AgentExecutionTrace", "ToolCallTrace"]


class ToolCallTrace(PlatformModel):
    """One tool invocation attached to an agent execution trace."""

    tool_name: str = Field(min_length=1, max_length=100)
    arguments_summary: dict[str, Any] = Field(default_factory=dict)
    output_summary: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime
    ended_at: datetime
    latency_ms: float = Field(ge=0.0)
    status: str = Field(min_length=1, max_length=32)
    error_type: str | None = Field(default=None, max_length=100)
    error_message: str | None = Field(default=None, max_length=1000)
    warnings: list[str] = Field(default_factory=list, max_length=20)


class AgentExecutionTrace(PlatformModel):
    """Safe, in-memory execution record for one logical agent invocation."""

    trace_id: str = Field(min_length=1, max_length=64)
    workflow_id: str | None = Field(default=None, max_length=128)
    user_id: str | None = Field(default=None, max_length=128)
    agent_name: str = Field(min_length=1, max_length=100)
    started_at: datetime
    ended_at: datetime
    latency_ms: float = Field(ge=0.0)
    input_summary: dict[str, Any] = Field(default_factory=dict)
    output_summary: dict[str, Any] = Field(default_factory=dict)
    status: str = Field(min_length=1, max_length=32)
    tool_calls: list[ToolCallTrace] = Field(default_factory=list, max_length=20)
    error_type: str | None = Field(default=None, max_length=100)
    error_message: str | None = Field(default=None, max_length=1000)
    warnings: list[str] = Field(default_factory=list, max_length=30)
    used_mock_llm: bool = False
    used_real_llm: bool = False
    data_source: str | None = Field(default=None, max_length=64)
