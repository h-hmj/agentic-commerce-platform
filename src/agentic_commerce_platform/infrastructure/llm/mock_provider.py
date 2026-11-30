"""Deterministic, fully offline LLM provider for development and tests."""

from __future__ import annotations

import json
from collections.abc import Sequence
from typing import Any

from agentic_commerce_platform.domain.errors import ExternalServiceError
from agentic_commerce_platform.infrastructure.llm.models import (
    LLMCompletion,
    LLMMessage,
    LLMToolCall,
)

__all__ = ["DEFAULT_MOCK_RESPONSE", "MockLLMProvider"]

DEFAULT_MOCK_RESPONSE = (
    "【MOCK LLM】这是离线模拟输出，不是真实大模型生成内容，"
    "也不包含真实商品推荐。"
)


class MockLLMProvider:
    """Offline provider with deterministic text and controllable tool calls.

    It never performs network I/O and never reads an API key. ``generate`` keeps
    the phase-one fixed-response behavior. ``complete_with_tools`` can consume a
    queue of pre-built completions in tests, or produce a deterministic
    ``search_catalog`` call from a JSON user message for the offline app.
    """

    def __init__(
        self,
        *,
        response: str | None = None,
        fail: bool = False,
        failure_message: str = "Mock LLM provider simulated a failure.",
        tool_responses: Sequence[LLMCompletion | BaseException] | None = None,
    ) -> None:
        """Configure fixed text, simulated failure, and optional tool responses."""
        if response is not None and not response.strip():
            raise ValueError("response must not be blank when provided")
        if not failure_message.strip():
            raise ValueError("failure_message must not be blank")
        self._response = response if response is not None else DEFAULT_MOCK_RESPONSE
        self._fail = fail
        self._failure_message = failure_message
        self._tool_responses = list(tool_responses or [])
        self._tool_call_counter = 0

    @property
    def is_configured_to_fail(self) -> bool:
        """Whether this provider will simulate a failure."""
        return self._fail

    @property
    def is_mock(self) -> bool:
        """Explicit marker used by traces and responses."""
        return True

    @property
    def provider_name(self) -> str:
        """Stable provider identifier."""
        return "mock"

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """Return a fixed mock string or raise a simulated external failure."""
        if self._fail:
            raise ExternalServiceError(
                self._failure_message,
                service_name="mock_llm",
                details={"provider": "mock"},
            )
        return self._response

    async def complete_with_tools(
        self,
        messages: list[LLMMessage],
        tools: list[dict[str, Any]],
        *,
        metadata: dict[str, Any] | None = None,
    ) -> LLMCompletion:
        """Return a queued completion or a deterministic catalog tool request."""
        if self._fail:
            raise ExternalServiceError(
                self._failure_message,
                service_name="mock_llm",
                details={"provider": "mock"},
            )
        if self._tool_responses:
            response = self._tool_responses.pop(0)
            if isinstance(response, BaseException):
                raise response
            return response

        tool_names = {
            tool.get("function", {}).get("name")
            for tool in tools
            if isinstance(tool, dict)
        }
        last_user = next(
            (message for message in reversed(messages) if message.role == "user"),
            None,
        )
        if "search_catalog" in tool_names and last_user and last_user.content:
            try:
                payload = json.loads(last_user.content)
            except (TypeError, ValueError):
                payload = None
            if isinstance(payload, dict) and str(payload.get("query", "")).strip():
                self._tool_call_counter += 1
                arguments: dict[str, Any] = {
                    "query": payload.get("query", ""),
                    "limit": payload.get("limit", 10),
                    "in_stock_only": payload.get("in_stock_only", False),
                }
                for key in ("category", "min_price", "max_price"):
                    if payload.get(key) is not None:
                        arguments[key] = payload[key]
                return LLMCompletion(
                    content=None,
                    tool_calls=[
                        LLMToolCall(
                            call_id=f"mock-call-{self._tool_call_counter}",
                            name="search_catalog",
                            arguments=arguments,
                        )
                    ],
                    finish_reason="tool_calls",
                    provider="mock",
                    model="mock-llm-v1",
                )

        return LLMCompletion(
            content=self._response,
            tool_calls=[],
            finish_reason="stop",
            provider="mock",
            model="mock-llm-v1",
        )
