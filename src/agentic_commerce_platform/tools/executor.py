"""Validated, timed, permission-aware, bounded tool executor."""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ValidationError

from agentic_commerce_platform.domain.security_models import AgentSecurityContext
from agentic_commerce_platform.domain.trace_models import AgentExecutionTrace
from agentic_commerce_platform.infrastructure.observability.trace_recorder import (
    TraceRecorder,
)
from agentic_commerce_platform.tools.models import (
    BaseTool,
    ToolCallBudget,
    ToolErrorCode,
    ToolExecutionResult,
)
from agentic_commerce_platform.tools.registry import (
    ToolNotFoundError,
    ToolPermissionError,
    ToolRegistry,
)
from agentic_commerce_platform.tools.security import (
    FailureBudget,
    ToolCallPolicy,
    ToolPolicyError,
)

__all__ = ["ToolExecutor"]

logger = logging.getLogger(__name__)


class ToolExecutor:
    """Execute registered tools without creating hidden dependencies.

    Every failure is converted to a structured :class:`ToolExecutionResult`.
    Tracing is best-effort and cannot change the business result.
    """

    def __init__(
        self,
        registry: ToolRegistry,
        *,
        trace_recorder: TraceRecorder | None = None,
        max_retries: int = 0,
        retry_backoff_seconds: float = 0.05,
        timeout_seconds: float = 5.0,
        policy: ToolCallPolicy | None = None,
    ) -> None:
        """Inject the registry, policy, timeout, retry, and trace dependencies."""
        if max_retries < 0:
            raise ValueError("max_retries must be zero or greater")
        if retry_backoff_seconds < 0:
            raise ValueError("retry_backoff_seconds must be zero or greater")
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        self._registry = registry
        self._trace_recorder = trace_recorder
        self._max_retries = max_retries
        self._retry_backoff_seconds = retry_backoff_seconds
        self._timeout_seconds = timeout_seconds
        self._policy = policy or ToolCallPolicy()

    async def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        agent_name: str,
        user_id: str | None = None,
        request_id: str | None = None,
        security_context: AgentSecurityContext | None = None,
        trace: AgentExecutionTrace | None = None,
        budget: ToolCallBudget | None = None,
        failure_budget: FailureBudget | None = None,
    ) -> ToolExecutionResult:
        """Validate, authorize, time, retry, and execute one tool invocation."""
        started_at = datetime.now(UTC)
        started_perf = time.perf_counter()
        context = security_context or AgentSecurityContext.for_agent(
            agent_name,
            user_id=user_id,
            request_id=request_id,
        )

        if failure_budget is not None and failure_budget.is_open:
            return self._finish_failure(
                tool_name=tool_name,
                arguments=arguments,
                agent_name=agent_name,
                trace=trace,
                started_at=started_at,
                started_perf=started_perf,
                status="failed",
                code=ToolErrorCode.FAILURE_BUDGET_EXHAUSTED,
                message="Request failure budget exhausted; tool call failed fast.",
                attempts=1,
                retry_count=0,
            )

        try:
            tool = self._registry.get(tool_name)
            self._registry.ensure_allowed(tool, agent_name)
        except ToolNotFoundError as exc:
            return self._fail_and_record_budget(
                tool_name=tool_name,
                arguments=arguments,
                agent_name=agent_name,
                trace=trace,
                started_at=started_at,
                started_perf=started_perf,
                status="denied",
                code=ToolErrorCode.NOT_FOUND,
                message=str(exc),
                error_type=type(exc).__name__,
                failure_budget=failure_budget,
            )
        except ToolPermissionError as exc:
            return self._fail_and_record_budget(
                tool_name=tool_name,
                arguments=arguments,
                agent_name=agent_name,
                trace=trace,
                started_at=started_at,
                started_perf=started_perf,
                status="denied",
                code=ToolErrorCode.PERMISSION_DENIED,
                message=str(exc),
                error_type=type(exc).__name__,
                failure_budget=failure_budget,
            )
        except ToolPolicyError as exc:
            if self._trace_recorder is not None:
                self._trace_recorder.record_event(
                    trace,
                    event_type="tool_policy_denied",
                    status="denied",
                    message=exc.message,
                    data={"agent_name": agent_name, "tool_name": tool_name},
                )
            return self._fail_and_record_budget(
                tool_name=tool_name,
                arguments=arguments,
                agent_name=agent_name,
                trace=trace,
                started_at=started_at,
                started_perf=started_perf,
                status="denied",
                code=exc.code,
                message=exc.message,
                error_type=type(exc).__name__,
                failure_budget=failure_budget,
            )
        except ValidationError as exc:
            return self._fail_and_record_budget(
                tool_name=tool_name,
                arguments=arguments,
                agent_name=agent_name,
                trace=trace,
                started_at=started_at,
                started_perf=started_perf,
                status="invalid",
                code=ToolErrorCode.INVALID_ARGUMENTS,
                message="Tool arguments failed schema validation.",
                error_type=type(exc).__name__,
                failure_budget=failure_budget,
            )

        try:
            payload = tool.definition.input_model.model_validate(arguments)
        except ValidationError as exc:
            return self._fail_and_record_budget(
                tool_name=tool_name,
                arguments=arguments,
                agent_name=agent_name,
                trace=trace,
                started_at=started_at,
                started_perf=started_perf,
                status="invalid",
                code=ToolErrorCode.INVALID_ARGUMENTS,
                message="Tool arguments failed schema validation.",
                error_type=type(exc).__name__,
                failure_budget=failure_budget,
            )

        try:
            self._policy.validate(tool.definition, payload, context)
        except ToolPolicyError as exc:
            if self._trace_recorder is not None:
                self._trace_recorder.record_event(
                    trace,
                    event_type="tool_policy_denied",
                    status="denied",
                    message=exc.message,
                    data={"agent_name": agent_name, "tool_name": tool_name},
                )
            return self._fail_and_record_budget(
                tool_name=tool_name,
                arguments=arguments,
                agent_name=agent_name,
                trace=trace,
                started_at=started_at,
                started_perf=started_perf,
                status="denied",
                code=exc.code,
                message=exc.message,
                error_type=type(exc).__name__,
                failure_budget=failure_budget,
            )

        if budget is not None and not budget.consume(
            tool_name,
            per_tool_max=tool.definition.max_calls,
        ):
            return self._fail_and_record_budget(
                tool_name=tool_name,
                arguments=arguments,
                agent_name=agent_name,
                trace=trace,
                started_at=started_at,
                started_perf=started_perf,
                status="failed",
                code=ToolErrorCode.CALL_LIMIT_EXCEEDED,
                message="Tool call limit exceeded for this agent run.",
                failure_budget=failure_budget,
            )

        attempts = 0
        retry_count = 0
        max_retries = min(self._max_retries, tool.definition.max_retries)
        while True:
            attempts += 1
            try:
                raw_output = await asyncio.wait_for(
                    tool.run(payload),
                    timeout=min(self._timeout_seconds, tool.definition.timeout_seconds),
                )
                if not isinstance(raw_output, BaseModel):
                    raise TypeError("tool output must be a Pydantic model")
                output = tool.definition.output_model.model_validate(
                    raw_output.model_dump(mode="python")
                )
            except asyncio.TimeoutError:
                failure_code = ToolErrorCode.TIMEOUT
                failure_message = (
                    f"Tool timed out after "
                    f"{min(self._timeout_seconds, tool.definition.timeout_seconds):.3f}s."
                )
                failure_type = "TimeoutError"
                failure_status = "timeout"
            except Exception as exc:
                failure_code = ToolErrorCode.EXECUTION_FAILED
                failure_message = f"Tool execution failed: {type(exc).__name__}."
                failure_type = type(exc).__name__
                failure_status = "failed"
            else:
                latency_ms = (time.perf_counter() - started_perf) * 1000.0
                if failure_budget is not None:
                    failure_budget.record_success()
                if self._trace_recorder is not None:
                    self._trace_recorder.record_tool_call(
                        trace,
                        tool_name=tool_name,
                        arguments_summary=arguments,
                        output_summary=output.model_dump(mode="json"),
                        started_at=started_at,
                        ended_at=datetime.now(UTC),
                        latency_ms=latency_ms,
                        status="success",
                        attempts=attempts,
                        retry_count=retry_count,
                    )
                return ToolExecutionResult(
                    tool_name=tool_name,
                    success=True,
                    output=output.model_dump(mode="json"),
                    latency_ms=latency_ms,
                    attempts=attempts,
                    retry_count=retry_count,
                )

            if self._should_retry(tool, failure_code, attempts, max_retries):
                retry_count += 1
                if self._trace_recorder is not None:
                    self._trace_recorder.record_retry(
                        trace,
                        attempt=attempts,
                        reason=f"Retrying read-only tool after {failure_code.value}.",
                        error_code=failure_code.value,
                    )
                if self._retry_backoff_seconds > 0:
                    await asyncio.sleep(self._retry_backoff_seconds * attempts)
                continue

            return self._fail_and_record_budget(
                tool_name=tool_name,
                arguments=arguments,
                agent_name=agent_name,
                trace=trace,
                started_at=started_at,
                started_perf=started_perf,
                status=failure_status,
                code=failure_code,
                message=failure_message,
                error_type=failure_type,
                attempts=attempts,
                retry_count=retry_count,
                failure_budget=failure_budget,
            )

    @staticmethod
    def _should_retry(
        tool: BaseTool,
        code: ToolErrorCode,
        attempts: int,
        max_retries: int,
    ) -> bool:
        """Retry only read-only transient failures within both caps."""
        if not tool.definition.read_only:
            return False
        if code not in {ToolErrorCode.TIMEOUT, ToolErrorCode.EXECUTION_FAILED}:
            return False
        return attempts <= max_retries

    def _fail_and_record_budget(
        self,
        *,
        tool_name: str,
        arguments: dict[str, Any],
        agent_name: str,
        trace: AgentExecutionTrace | None,
        started_at: datetime,
        started_perf: float,
        status: str,
        code: ToolErrorCode,
        message: str,
        error_type: str | None = None,
        attempts: int = 1,
        retry_count: int = 0,
        failure_budget: FailureBudget | None = None,
    ) -> ToolExecutionResult:
        """Record failure budget state and build a failure result."""
        if failure_budget is not None:
            failure_budget.record_failure()
        return self._finish_failure(
            tool_name=tool_name,
            arguments=arguments,
            agent_name=agent_name,
            trace=trace,
            started_at=started_at,
            started_perf=started_perf,
            status=status,
            code=code,
            message=message,
            error_type=error_type,
            attempts=attempts,
            retry_count=retry_count,
        )

    def _finish_failure(
        self,
        *,
        tool_name: str,
        arguments: dict[str, Any],
        agent_name: str,
        trace: AgentExecutionTrace | None,
        started_at: datetime,
        started_perf: float,
        status: str,
        code: ToolErrorCode,
        message: str,
        error_type: str | None = None,
        attempts: int = 1,
        retry_count: int = 0,
    ) -> ToolExecutionResult:
        """Build a failure result and record a best-effort tool trace."""
        latency_ms = (time.perf_counter() - started_perf) * 1000.0
        if self._trace_recorder is not None:
            self._trace_recorder.record_tool_call(
                trace,
                tool_name=tool_name,
                arguments_summary=arguments,
                output_summary={"agent_name": agent_name},
                started_at=started_at,
                ended_at=datetime.now(UTC),
                latency_ms=latency_ms,
                status=status,
                error_type=error_type,
                error_message=message,
                error_code=code.value,
                attempts=attempts,
                retry_count=retry_count,
            )
        return ToolExecutionResult(
            tool_name=tool_name,
            success=False,
            error_code=code.value,
            error_message=message,
            latency_ms=latency_ms,
            attempts=attempts,
            retry_count=retry_count,
        )
