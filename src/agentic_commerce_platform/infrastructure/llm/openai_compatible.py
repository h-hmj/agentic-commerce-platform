"""OpenAI-compatible chat-completions provider using httpx."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any
from urllib.parse import urlparse

import httpx

from agentic_commerce_platform.domain.errors import ExternalServiceError
from agentic_commerce_platform.infrastructure.llm.models import (
    LLMCompletion,
    LLMMessage,
    LLMToolCall,
)

__all__ = ["OpenAICompatibleLLMProvider"]

logger = logging.getLogger(__name__)


class OpenAICompatibleLLMProvider:
    """Real HTTP provider for OpenAI-compatible ``/chat/completions`` APIs.

    The provider only speaks the documented HTTP contract. It does not assume a
    particular vendor SDK. API keys are held in memory and never logged.
    """

    def __init__(
        self,
        *,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: float = 20.0,
        max_tokens: int = 512,
        temperature: float = 0.2,
        max_retries: int = 1,
        backoff_seconds: float = 0.2,
        max_backoff_seconds: float = 2.0,
        retry_on_rate_limit: bool = True,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        """Validate configuration and optionally inject an HTTP client."""
        normalized_key = api_key.strip()
        normalized_base = base_url.strip().rstrip("/")
        normalized_model = model.strip()
        if not normalized_key:
            raise ValueError("api_key must not be blank")
        if not normalized_base:
            raise ValueError("base_url must not be blank")
        parsed = urlparse(normalized_base)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ValueError("base_url must be an absolute http(s) URL")
        if not normalized_model:
            raise ValueError("model must not be blank")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if max_tokens <= 0:
            raise ValueError("max_tokens must be positive")
        if max_retries < 0 or max_retries > 5:
            raise ValueError("max_retries must be between 0 and 5")
        if backoff_seconds < 0 or max_backoff_seconds < backoff_seconds:
            raise ValueError("invalid retry backoff configuration")

        self._api_key = normalized_key
        self._base_url = normalized_base
        self._model = normalized_model
        self._timeout_seconds = float(timeout_seconds)
        self._max_tokens = max_tokens
        self._temperature = temperature
        self._max_retries = max_retries
        self._backoff_seconds = float(backoff_seconds)
        self._max_backoff_seconds = float(max_backoff_seconds)
        self._retry_on_rate_limit = retry_on_rate_limit
        self._client = client

    @property
    def is_mock(self) -> bool:
        """This is a real provider adapter, even when a test transport is used."""
        return False

    @property
    def provider_name(self) -> str:
        """Stable provider identifier."""
        return "openai_compatible"

    def _endpoint(self) -> str:
        """Build the chat-completions endpoint from the configured base URL."""
        if self._base_url.endswith("/chat/completions"):
            return self._base_url
        return f"{self._base_url}/chat/completions"

    async def generate(
        self,
        prompt: str,
        *,
        system_prompt: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> str:
        """Generate plain text through the configured compatible endpoint."""
        messages: list[LLMMessage] = []
        if system_prompt:
            messages.append(LLMMessage(role="system", content=system_prompt))
        messages.append(LLMMessage(role="user", content=prompt))
        completion = await self._request(
            {
                "model": self._model,
                "messages": [self._message_payload(message) for message in messages],
                "max_tokens": self._max_tokens,
                "temperature": self._temperature,
            }
        )
        if not completion.content:
            raise ExternalServiceError(
                "LLM response did not contain text content.",
                service_name="openai_compatible",
                code="llm_invalid_response",
            )
        return completion.content

    async def complete_with_tools(
        self,
        messages: list[LLMMessage],
        tools: list[dict[str, Any]],
        *,
        metadata: dict[str, Any] | None = None,
    ) -> LLMCompletion:
        """Call the endpoint with OpenAI-style tool definitions."""
        payload: dict[str, Any] = {
            "model": self._model,
            "messages": [self._message_payload(message) for message in messages],
            "max_tokens": self._max_tokens,
            "temperature": self._temperature,
        }
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = "auto"
        return await self._request(payload)

    @staticmethod
    def _message_payload(message: LLMMessage) -> dict[str, Any]:
        """Serialize a normalized message into the OpenAI wire shape."""
        payload: dict[str, Any] = {"role": message.role}
        if message.content is not None:
            payload["content"] = message.content
        if message.name is not None:
            payload["name"] = message.name
        if message.tool_call_id is not None:
            payload["tool_call_id"] = message.tool_call_id
        return payload

    async def _request(self, payload: dict[str, Any]) -> LLMCompletion:
        """POST with bounded retries for transient provider failures."""
        retries = 0
        while True:
            try:
                completion = await self._request_once(payload)
            except ExternalServiceError as exc:
                if retries >= self._max_retries or not self._retryable(exc):
                    raise
                retries += 1
                delay = min(
                    self._max_backoff_seconds,
                    self._backoff_seconds * (2 ** (retries - 1)),
                )
                logger.warning(
                    "llm_request_retrying",
                    extra={
                        "attempt": retries,
                        "error_code": exc.code,
                        "provider": self.provider_name,
                    },
                )
                if delay > 0:
                    await asyncio.sleep(delay)
                continue
            return completion.model_copy(update={"retry_count": retries})

    def _retryable(self, exc: ExternalServiceError) -> bool:
        """Only retry transient network/timeout/5xx/bounded-429 failures."""
        if exc.code in {"llm_timeout", "llm_unavailable"}:
            return True
        if exc.code == "llm_rate_limited":
            return self._retry_on_rate_limit
        if exc.code == "llm_http_error":
            status = exc.details.get("status_code")
            return isinstance(status, int) and status >= 500
        return False

    async def _request_once(self, payload: dict[str, Any]) -> LLMCompletion:
        """POST one request and map transport/protocol errors to safe exceptions."""
        owned_client = self._client is None
        client = self._client or httpx.AsyncClient()
        try:
            try:
                response = await client.post(
                    self._endpoint(),
                    headers={
                        "Authorization": f"Bearer {self._api_key}",
                        "Content-Type": "application/json",
                    },
                    json=payload,
                    timeout=self._timeout_seconds,
                )
                response.raise_for_status()
            except httpx.TimeoutException as exc:
                raise ExternalServiceError(
                    "LLM request timed out.",
                    service_name="openai_compatible",
                    code="llm_timeout",
                ) from exc
            except httpx.HTTPStatusError as exc:
                status = exc.response.status_code
                code = "llm_rate_limited" if status == 429 else "llm_http_error"
                raise ExternalServiceError(
                    f"LLM endpoint returned HTTP {status}.",
                    service_name="openai_compatible",
                    code=code,
                    details={"status_code": status},
                ) from exc
            except httpx.RequestError as exc:
                raise ExternalServiceError(
                    "LLM endpoint is unavailable.",
                    service_name="openai_compatible",
                    code="llm_unavailable",
                ) from exc

            try:
                body = response.json()
            except ValueError as exc:
                raise ExternalServiceError(
                    "LLM endpoint returned invalid JSON.",
                    service_name="openai_compatible",
                    code="llm_invalid_response",
                ) from exc
            return self._parse_completion(body)
        finally:
            if owned_client:
                await client.aclose()

    def _parse_completion(self, body: Any) -> LLMCompletion:
        """Validate a chat-completions body and parse structured tool calls."""
        if not isinstance(body, dict):
            raise self._invalid_response("LLM response root must be an object.")
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            raise self._invalid_response("LLM response has no choices.")
        first = choices[0]
        if not isinstance(first, dict) or not isinstance(first.get("message"), dict):
            raise self._invalid_response("LLM response choice has no message.")
        message = first["message"]
        content = message.get("content")
        if content is not None and not isinstance(content, str):
            raise self._invalid_response("LLM message content must be text or null.")

        raw_tool_calls = message.get("tool_calls") or []
        if not isinstance(raw_tool_calls, list):
            raise self._invalid_response("LLM tool_calls must be a list.")
        tool_calls: list[LLMToolCall] = []
        for index, raw_call in enumerate(raw_tool_calls):
            if not isinstance(raw_call, dict):
                raise self._invalid_response("LLM tool call must be an object.")
            function = raw_call.get("function")
            if not isinstance(function, dict):
                raise self._invalid_response("LLM tool call has no function.")
            name = function.get("name")
            if not isinstance(name, str) or not name.strip():
                raise self._invalid_response("LLM tool call has no name.")
            raw_arguments = function.get("arguments", {})
            if isinstance(raw_arguments, str):
                try:
                    arguments = json.loads(raw_arguments)
                except ValueError as exc:
                    raise self._invalid_response(
                        "LLM tool arguments are not valid JSON."
                    ) from exc
            else:
                arguments = raw_arguments
            if not isinstance(arguments, dict):
                raise self._invalid_response("LLM tool arguments must be an object.")
            tool_calls.append(
                LLMToolCall(
                    call_id=str(raw_call.get("id") or f"call-{index + 1}"),
                    name=name.strip(),
                    arguments=arguments,
                )
            )

        usage = body.get("usage")
        return LLMCompletion(
            content=content,
            tool_calls=tool_calls,
            finish_reason=first.get("finish_reason"),
            provider=self.provider_name,
            model=str(body.get("model") or self._model),
            usage=usage if isinstance(usage, dict) else {},
        )

    @staticmethod
    def _invalid_response(message: str) -> ExternalServiceError:
        """Create a sanitized protocol error without echoing the raw response."""
        return ExternalServiceError(
            message,
            service_name="openai_compatible",
            code="llm_invalid_response",
        )
