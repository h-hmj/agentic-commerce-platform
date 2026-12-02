"""LLM provider configuration and protocol tests with no network access."""

from __future__ import annotations

import asyncio
import json
import secrets

import httpx
import pytest

from agentic_commerce_platform.domain.errors import ConfigurationError, ExternalServiceError
from agentic_commerce_platform.infrastructure.llm import (
    LLMCompletion,
    LLMMessage,
    LLMProvider,
    LLMToolCall,
    MockLLMProvider,
    OpenAICompatibleLLMProvider,
    ToolCallingProvider,
    build_llm_provider,
)
from agentic_commerce_platform.settings import Settings

TEST_API_KEY = secrets.token_urlsafe(24)


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "app_env": "test",
        "llm_provider": "mock",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


async def test_mock_provider_supports_text_and_deterministic_tool_call() -> None:
    """Mock remains offline while implementing the tool-calling protocol."""
    provider = MockLLMProvider()
    assert isinstance(provider, LLMProvider)
    assert isinstance(provider, ToolCallingProvider)
    assert provider.is_mock is True

    assert "MOCK LLM" in await provider.generate("ignored")

    completion = await provider.complete_with_tools(
        [
            LLMMessage(
                role="user",
                content=json.dumps({"query": "python", "category": "books", "limit": 3}),
            )
        ],
        [
            {
                "type": "function",
                "function": {
                    "name": "search_catalog",
                    "description": "search",
                    "parameters": {"type": "object"},
                },
            }
        ],
    )
    assert completion.tool_calls[0].name == "search_catalog"
    assert completion.tool_calls[0].arguments["query"] == "python"
    assert completion.tool_calls[0].arguments["limit"] == 3


async def test_mock_provider_returns_queued_completion_and_failure() -> None:
    """Tests can simulate malformed or failed provider responses without I/O."""
    queued = LLMCompletion(
        content=None,
        tool_calls=[LLMToolCall(call_id="c-1", name="unknown_tool", arguments={})],
        provider="mock",
    )
    provider = MockLLMProvider(tool_responses=[queued])
    completion = await provider.complete_with_tools([], [])
    assert completion.tool_calls[0].name == "unknown_tool"

    failing = MockLLMProvider(fail=True)
    with pytest.raises(ExternalServiceError):
        await failing.complete_with_tools([], [])


def test_mock_provider_is_the_default_and_real_config_is_validated() -> None:
    """Factory defaults offline and rejects incomplete real-provider config."""
    assert isinstance(build_llm_provider(_settings()), MockLLMProvider)

    with pytest.raises(ConfigurationError, match="LLM_API_KEY"):
        build_llm_provider(
            _settings(
                llm_provider="openai_compatible",
                llm_base_url="https://example.test/v1",
                llm_model="real-model",
                llm_api_key="",
            )
        )
    with pytest.raises(ConfigurationError, match="LLM_BASE_URL"):
        build_llm_provider(
            _settings(
                llm_provider="openai_compatible",
                llm_model="real-model",
                llm_api_key=TEST_API_KEY,
            )
        )
    with pytest.raises(ConfigurationError, match="LLM_MODEL"):
        build_llm_provider(
            _settings(
                llm_provider="openai_compatible",
                llm_base_url="https://example.test/v1",
                llm_api_key=TEST_API_KEY,
            )
        )


@pytest.mark.asyncio
async def test_openai_compatible_provider_parses_text_and_tool_calls() -> None:
    """The real adapter speaks the OpenAI-compatible HTTP shape via MockTransport."""
    seen_headers: list[str] = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen_headers.append(request.headers.get("authorization", ""))
        payload = json.loads(request.content)
        assert payload["model"] == "test-model"
        return httpx.Response(
            200,
            json={
                "model": "test-model",
                "choices": [
                    {
                        "message": {
                            "content": "hello",
                            "tool_calls": [
                                {
                                    "id": "call-1",
                                    "type": "function",
                                    "function": {
                                        "name": "search_catalog",
                                        "arguments": '{"query": "python"}',
                                    },
                                }
                            ],
                        },
                        "finish_reason": "stop",
                    }
                ],
                "usage": {"total_tokens": 5},
            },
        )

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        provider = OpenAICompatibleLLMProvider(
            api_key=TEST_API_KEY,
            base_url="https://example.test/v1",
            model="test-model",
            client=client,
        )
        completion = await provider.complete_with_tools(
            [LLMMessage(role="user", content="find python")],
            [],
        )
        text = await provider.generate("hello")
    assert text == "hello"
    assert completion.content == "hello"
    assert completion.tool_calls[0].arguments == {"query": "python"}
    assert seen_headers and seen_headers[0] == f"Bearer {TEST_API_KEY}"


@pytest.mark.asyncio
async def test_openai_compatible_provider_maps_timeout_and_http_errors() -> None:
    """Timeouts and HTTP errors expose stable codes, never raw provider bodies."""
    async def slow_handler(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(0.01)
        raise httpx.ReadTimeout("simulated timeout", request=request)

    async with httpx.AsyncClient(transport=httpx.MockTransport(slow_handler)) as client:
        provider = OpenAICompatibleLLMProvider(
            api_key=TEST_API_KEY,
            base_url="https://example.test/v1",
            model="test-model",
            timeout_seconds=0.01,
            client=client,
        )
        with pytest.raises(ExternalServiceError) as timeout_error:
            await provider.generate("hello")
    assert timeout_error.value.code == "llm_timeout"

    async def rate_handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": "rate limited"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(rate_handler)) as client:
        provider = OpenAICompatibleLLMProvider(
            api_key=TEST_API_KEY,
            base_url="https://example.test/v1",
            model="test-model",
            client=client,
        )
        with pytest.raises(ExternalServiceError) as rate_error:
            await provider.generate("hello")
    assert rate_error.value.code == "llm_rate_limited"


@pytest.mark.asyncio
async def test_openai_provider_retries_5xx_and_does_not_retry_401() -> None:
    """Transient 5xx retries; auth failures fail immediately."""
    calls = {"count": 0}

    async def retry_handler(_: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] == 1:
            return httpx.Response(500, json={"error": "temporary"})
        return httpx.Response(
            200,
            json={
                "model": "test-model",
                "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(retry_handler)) as client:
        provider = OpenAICompatibleLLMProvider(
            api_key=TEST_API_KEY,
            base_url="https://example.test/v1",
            model="test-model",
            max_retries=1,
            backoff_seconds=0,
            client=client,
        )
        text = await provider.generate("hello")
    assert text == "ok"
    assert calls["count"] == 2

    auth_calls = {"count": 0}

    async def auth_handler(_: httpx.Request) -> httpx.Response:
        auth_calls["count"] += 1
        return httpx.Response(401, json={"error": "unauthorized"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(auth_handler)) as client:
        provider = OpenAICompatibleLLMProvider(
            api_key=TEST_API_KEY,
            base_url="https://example.test/v1",
            model="test-model",
            max_retries=3,
            backoff_seconds=0,
            client=client,
        )
        with pytest.raises(ExternalServiceError) as auth_error:
            await provider.generate("hello")
    assert auth_error.value.code == "llm_http_error"
    assert auth_calls["count"] == 1


@pytest.mark.asyncio
async def test_openai_provider_retry_limit_is_bounded() -> None:
    """A provider retry configuration cannot cause unbounded calls."""
    calls = {"count": 0}

    async def always_500(_: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        return httpx.Response(500, json={"error": "down"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(always_500)) as client:
        provider = OpenAICompatibleLLMProvider(
            api_key=TEST_API_KEY,
            base_url="https://example.test/v1",
            model="test-model",
            max_retries=2,
            backoff_seconds=0,
            client=client,
        )
        with pytest.raises(ExternalServiceError) as error:
            await provider.generate("hello")

    assert error.value.code == "llm_http_error"
    assert calls["count"] == 3


@pytest.mark.asyncio
async def test_openai_provider_retry_count_is_exposed() -> None:
    """Retry count is retained for optional trace/metrics integration."""
    calls = {"count": 0}

    async def handler(_: httpx.Request) -> httpx.Response:
        calls["count"] += 1
        if calls["count"] < 2:
            return httpx.Response(503, json={"error": "temporary"})
        return httpx.Response(
            200,
            json={
                "model": "test-model",
                "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}],
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = OpenAICompatibleLLMProvider(
            api_key=TEST_API_KEY,
            base_url="https://example.test/v1",
            model="test-model",
            max_retries=1,
            backoff_seconds=0,
            client=client,
        )
        completion = await provider.complete_with_tools([], [])
    assert completion.retry_count == 1


@pytest.mark.asyncio
async def test_openai_compatible_provider_rejects_invalid_json_and_tool_args() -> None:
    """Malformed bodies and tool arguments are not silently accepted."""
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(
            lambda _: httpx.Response(200, text="not-json")
        )
    ) as client:
        provider = OpenAICompatibleLLMProvider(
            api_key=TEST_API_KEY,
            base_url="https://example.test/v1",
            model="test-model",
            client=client,
        )
        with pytest.raises(ExternalServiceError) as invalid:
            await provider.generate("hello")
    assert invalid.value.code == "llm_invalid_response"

    async def bad_tool_args(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": None,
                            "tool_calls": [
                                {
                                    "id": "c-1",
                                    "function": {
                                        "name": "search_catalog",
                                        "arguments": "{not-json",
                                    },
                                }
                            ],
                        }
                    }
                ]
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(bad_tool_args)) as client:
        provider = OpenAICompatibleLLMProvider(
            api_key=TEST_API_KEY,
            base_url="https://example.test/v1",
            model="test-model",
            client=client,
        )
        with pytest.raises(ExternalServiceError) as bad_args:
            await provider.complete_with_tools([], [])
    assert bad_args.value.code == "llm_invalid_response"
