"""Provider-agnostic LLM interfaces, including optional tool calling."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from agentic_commerce_platform.infrastructure.llm.models import (
    LLMCompletion,
    LLMMessage,
)

__all__ = ["LLMProvider", "ToolCallingProvider"]


@runtime_checkable
class LLMProvider(Protocol):
    """Minimal asynchronous contract implemented by every LLM adapter."""

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """Generate a text completion.

        Args:
            prompt: User/task prompt. Implementations must not log it verbatim.
            system_prompt: Optional system-level instruction.
            metadata: Optional non-sensitive tracing metadata.

        Returns:
            Generated text.
        """
        ...


@runtime_checkable
class ToolCallingProvider(Protocol):
    """Optional provider extension for OpenAI-style function/tool calling."""

    async def complete_with_tools(
        self,
        messages: list[LLMMessage],
        tools: list[dict[str, Any]],
        *,
        metadata: dict[str, Any] | None = None,
    ) -> LLMCompletion:
        """Return either explanatory text or structured tool calls."""
        ...
