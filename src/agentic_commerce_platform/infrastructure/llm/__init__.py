"""LLM provider abstraction, offline mock, and provider composition."""

from __future__ import annotations

from typing import Any

from agentic_commerce_platform.domain.errors import ConfigurationError
from agentic_commerce_platform.infrastructure.llm.base import (
    LLMProvider,
    ToolCallingProvider,
)
from agentic_commerce_platform.infrastructure.llm.mock_provider import (
    DEFAULT_MOCK_RESPONSE,
    MockLLMProvider,
)
from agentic_commerce_platform.infrastructure.llm.models import (
    LLMCompletion,
    LLMMessage,
    LLMToolCall,
)
from agentic_commerce_platform.infrastructure.llm.openai_compatible import (
    OpenAICompatibleLLMProvider,
)
from agentic_commerce_platform.settings import Settings

__all__ = [
    "DEFAULT_MOCK_RESPONSE",
    "LLMCompletion",
    "LLMMessage",
    "LLMProvider",
    "LLMToolCall",
    "MockLLMProvider",
    "OpenAICompatibleLLMProvider",
    "ToolCallingProvider",
    "build_llm_provider",
]


def build_llm_provider(
    settings: Settings,
    *,
    client: Any | None = None,
) -> LLMProvider:
    """Build the configured provider without hard-coding provider calls in agents.

    Args:
        settings: Validated application settings.
        client: Optional injected ``httpx.AsyncClient`` for real-provider tests.

    Returns:
        A provider implementing :class:`LLMProvider`; real providers also
        implement the optional :class:`ToolCallingProvider` extension.

    Raises:
        ConfigurationError: If required real-provider configuration is missing.
    """
    if settings.llm_provider == "mock":
        return MockLLMProvider()

    if settings.llm_provider != "openai_compatible":
        raise ConfigurationError(
            f"No LLM provider implementation is registered for {settings.llm_provider!r}."
        )

    api_key = settings.llm_api_key.get_secret_value().strip()
    if not api_key:
        raise ConfigurationError(
            "LLM_API_KEY is required when LLM_PROVIDER=openai_compatible."
        )
    if settings.llm_base_url is None:
        raise ConfigurationError(
            "LLM_BASE_URL is required when LLM_PROVIDER=openai_compatible."
        )
    if settings.llm_model.strip() == "mock-llm-v1":
        raise ConfigurationError(
            "LLM_MODEL must be set to a real provider model when "
            "LLM_PROVIDER=openai_compatible."
        )
    return OpenAICompatibleLLMProvider(
        api_key=api_key,
        base_url=str(settings.llm_base_url),
        model=settings.llm_model,
        timeout_seconds=settings.llm_timeout_seconds,
        max_retries=settings.llm_max_retries,
        backoff_seconds=settings.llm_backoff_seconds,
        max_backoff_seconds=settings.llm_max_backoff_seconds,
        retry_on_rate_limit=settings.llm_retry_on_rate_limit,
        client=client,
    )
