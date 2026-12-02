"""Common lifecycle, timing, logging, timeout, and retry behavior for agents."""

from __future__ import annotations

import asyncio
import logging
import time
from abc import ABC, abstractmethod
from typing import Any

from agentic_commerce_platform.domain.errors import EcommercePlatformError
from agentic_commerce_platform.domain.models import AgentResult
from agentic_commerce_platform.domain.trace_models import AgentExecutionTrace
from agentic_commerce_platform.infrastructure.observability.logging import agent_log_context
from agentic_commerce_platform.infrastructure.observability.trace_recorder import (
    TraceRecorder,
)

__all__ = ["BaseAgent"]

logger = logging.getLogger(__name__)
_MAX_ERROR_LENGTH = 1000


class BaseAgent(ABC):
    """Abstract base class for all agents.

    Subclasses implement :meth:`execute` and return a structured
    :class:`AgentResult`. :meth:`run` owns cross-cutting concerns: timing,
    logging, timeout enforcement, exception-to-result conversion, and an
    overridable retry policy.
    """

    def __init__(
        self,
        *,
        name: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 0,
        retry_backoff_seconds: float = 0.0,
        trace_recorder: TraceRecorder | None = None,
    ) -> None:
        """Initialize the agent.

        Args:
            name: Non-blank logical agent name.
            timeout_seconds: Per-attempt timeout in seconds.
            max_retries: Number of retries after the initial attempt.
            retry_backoff_seconds: Delay between retry attempts.

        Raises:
            ValueError: If any execution policy value is invalid.
        """
        normalized_name = name.strip()
        if not normalized_name:
            raise ValueError("agent name must not be blank")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be greater than zero")
        if max_retries < 0:
            raise ValueError("max_retries must be zero or greater")
        if retry_backoff_seconds < 0:
            raise ValueError("retry_backoff_seconds must be zero or greater")

        self.name = normalized_name
        self.timeout_seconds = float(timeout_seconds)
        self.max_retries = max_retries
        self.retry_backoff_seconds = float(retry_backoff_seconds)
        self._trace_recorder = trace_recorder

    async def run(self, **kwargs: Any) -> AgentResult:
        """Execute the agent and always return a structured result for failures.

        Cancellation and interpreter-level exceptions are not swallowed. All
        ordinary agent exceptions are converted to a failed :class:`AgentResult`
        and logged with server-side context; the public API layer decides how to
        expose that failure safely.

        Args:
            **kwargs: Agent-specific input passed to :meth:`execute`.

        Returns:
            A successful or failed structured agent result with measured latency.
        """
        started_at = time.perf_counter()
        max_attempts = self.max_retries + 1
        trace = self._start_trace(kwargs)

        with agent_log_context(self.name):
            logger.info("agent_started", extra={"attempt": 1})

            for attempt in range(1, max_attempts + 1):
                trace_kwargs = dict(kwargs)
                if trace is not None:
                    trace_kwargs["_trace"] = trace
                try:
                    raw_result = await asyncio.wait_for(
                        self.execute(**trace_kwargs),
                        timeout=self.timeout_seconds,
                    )
                    if not isinstance(raw_result, AgentResult):
                        raise TypeError(
                            f"{type(self).__name__}.execute() must return AgentResult, "
                            f"got {type(raw_result).__name__}"
                        )
                except asyncio.TimeoutError as exc:
                    error = (
                        f"TimeoutError: Agent '{self.name}' exceeded "
                        f"timeout of {self.timeout_seconds:.3f}s."
                    )
                    if self._can_retry(exc, attempt, max_attempts):
                        await self._handle_retry(exc, attempt, trace=trace)
                        continue
                    return self._failure_result(
                        error,
                        started_at,
                        exc,
                        attempt,
                        trace=trace,
                        status="timeout",
                        error_code_override="agent_timeout",
                    )
                except Exception as exc:
                    error = self._format_error(exc)
                    if self._can_retry(exc, attempt, max_attempts):
                        await self._handle_retry(exc, attempt, trace=trace)
                        continue
                    return self._failure_result(
                        error,
                        started_at,
                        exc,
                        attempt,
                        trace=trace,
                    )

                latency_ms = (time.perf_counter() - started_at) * 1000.0
                data = raw_result.data if isinstance(raw_result.data, dict) else {}
                result = raw_result.model_copy(
                    update={
                        "agent_name": self.name,
                        "latency_ms": latency_ms,
                        "trace_id": trace.trace_id if trace is not None else None,
                        "degraded": bool(
                            raw_result.degraded or data.get("degraded", False)
                        ),
                    }
                )
                self._finish_trace(trace, result, latency_ms)
                if result.success:
                    logger.info(
                        "agent_completed",
                        extra={"attempt": attempt, "duration_ms": round(latency_ms, 2)},
                    )
                else:
                    logger.warning(
                        "agent_completed_with_failure",
                        extra={"attempt": attempt, "duration_ms": round(latency_ms, 2)},
                    )
                return result

        # The loop always returns or continues; this is defensive and should
        # only be reached if the retry policy is changed incorrectly.
        raise RuntimeError(f"Agent '{self.name}' exited without a result")

    def _can_retry(self, exc: BaseException, attempt: int, max_attempts: int) -> bool:
        """Return whether another attempt is allowed by policy."""
        return attempt < max_attempts and self._should_retry(exc, attempt)

    def _should_retry(self, exc: BaseException, attempt: int) -> bool:
        """Retry-policy extension point.

        The default never retries. Subclasses can override this hook to retry
        transient provider failures while retaining the base class's consistent
        logging and result handling.

        Args:
            exc: The exception raised by the attempt.
            attempt: One-based number of the attempt that just failed.

        Returns:
            ``True`` to make another attempt, otherwise ``False``.
        """
        return False

    async def _handle_retry(
        self,
        exc: BaseException,
        attempt: int,
        *,
        trace: AgentExecutionTrace | None = None,
    ) -> None:
        """Log a retry decision, record it, and wait for the configured backoff."""
        if self._trace_recorder is not None:
            self._trace_recorder.record_retry(
                trace,
                attempt=attempt,
                reason=f"Retrying agent after {type(exc).__name__}.",
                error_code=exc.code if isinstance(exc, EcommercePlatformError) else None,
            )
        extra: dict[str, Any] = {"attempt": attempt}
        if isinstance(exc, EcommercePlatformError):
            extra["error_code"] = exc.code
        logger.warning(
            "agent_attempt_failed_retrying: %s",
            self._format_error(exc),
            extra=extra,
        )
        if self.retry_backoff_seconds > 0:
            await asyncio.sleep(self.retry_backoff_seconds)

    def _failure_result(
        self,
        error: str,
        started_at: float,
        exc: BaseException,
        attempt: int,
        *,
        trace: AgentExecutionTrace | None = None,
        status: str = "failed",
        error_code_override: str | None = None,
    ) -> AgentResult:
        """Log a terminal failure, finish its trace, and build a safe result."""
        latency_ms = (time.perf_counter() - started_at) * 1000.0
        extra: dict[str, Any] = {
            "attempt": attempt,
            "duration_ms": round(latency_ms, 2),
        }
        if isinstance(exc, EcommercePlatformError):
            extra["error_code"] = exc.code
        logger.error(
            "agent_failed: %s",
            error,
            extra=extra,
            exc_info=(type(exc), exc, exc.__traceback__),
        )
        error_code = error_code_override or (
            exc.code if isinstance(exc, EcommercePlatformError) else None
        )
        if self._trace_recorder is not None and trace is not None:
            self._trace_recorder.finish_agent(
                trace,
                status=status,
                output_summary={},
                latency_ms=latency_ms,
                error_type=type(exc).__name__,
                error_message=error,
                warnings=[],
                error_code=error_code,
            )
        return AgentResult(
            agent_name=self.name,
            success=False,
            latency_ms=latency_ms,
            error=error,
            confidence=None,
            trace_id=trace.trace_id if trace is not None else None,
            error_code=error_code,
            data={},
        )

    def _start_trace(self, kwargs: dict[str, Any]) -> AgentExecutionTrace | None:
        """Create an execution trace with provider and request context."""
        if self._trace_recorder is None:
            return None
        request = kwargs.get("request")
        user_id = kwargs.get("_user_id") or getattr(request, "user_id", None)
        workflow_id = kwargs.get("_workflow_id")
        if workflow_id is None:
            workflow_id = kwargs.get("request_id")
        input_summary = {
            key: value for key, value in kwargs.items() if not key.startswith("_")
        }
        provider = getattr(self, "_llm_provider", None)
        is_mock = bool(getattr(provider, "is_mock", False))
        is_real = provider is not None and not is_mock
        return self._trace_recorder.start_agent(
            agent_name=self.name,
            request_id=str(workflow_id) if workflow_id else None,
            user_id=str(user_id) if user_id else None,
            input_summary=input_summary,
            used_mock_llm=is_mock,
            used_real_llm=is_real,
        )

    def _finish_trace(
        self,
        trace: AgentExecutionTrace | None,
        result: AgentResult,
        latency_ms: float,
    ) -> None:
        """Finish a trace from the structured result without changing the result."""
        if self._trace_recorder is None or trace is None:
            return
        data = result.data if isinstance(result.data, dict) else {}
        data_source = data.get("data_source") or data.get("source")
        warnings = data.get("warnings", [])
        status = "success" if result.success else "failed"
        self._trace_recorder.finish_agent(
            trace,
            status=status,
            output_summary=data,
            latency_ms=latency_ms,
            error_type=None if result.success else "AgentResultFailure",
            error_message=result.error,
            warnings=[str(item) for item in warnings] if isinstance(warnings, list) else [],
            data_source=str(data_source) if data_source is not None else None,
            error_code=result.error_code,
            degraded=result.degraded,
        )

    @staticmethod
    def _format_error(exc: BaseException) -> str:
        """Format an exception into a bounded error string for AgentResult."""
        message = str(exc).strip()
        rendered = f"{type(exc).__name__}: {message}" if message else type(exc).__name__
        if len(rendered) > _MAX_ERROR_LENGTH:
            return f"{rendered[: _MAX_ERROR_LENGTH - 3]}..."
        return rendered

    @abstractmethod
    async def execute(self, **kwargs: Any) -> AgentResult:
        """Perform the agent-specific work.

        Implementations should raise exceptions on failure rather than
        swallowing them; :meth:`run` converts them into a failed result and
        records the failure.

        Args:
            **kwargs: Agent-specific input.

        Returns:
            A structured agent result.
        """
        raise NotImplementedError
