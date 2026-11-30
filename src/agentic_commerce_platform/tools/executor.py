"""Validated, timed, permission-aware tool executor."""

from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ValidationError

from agentic_commerce_platform.domain.trace_models import AgentExecutionTrace
from agentic_commerce_platform.infrastructure.observability.trace_recorder import (
    TraceRecorder,
)
from agentic_commerce_platform.tools.models import (
    ToolCallBudget,
    ToolErrorCode,
    ToolExecutionResult,
)
from agentic_commerce_platform.tools.registry import (
    ToolNotFoundError,
    ToolPermissionError,
    ToolRegistry,
)

__all__ = ["ToolExecutor"]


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
    ) -> None:
        """Inject the registry and optional trace recorder."""
        self._registry = registry
        self._trace_recorder = trace_recorder

    async def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        *,
        agent_name: str,
        trace: AgentExecutionTrace | None = None,
        budget: ToolCallBudget | None = None,
    ) -> ToolExecutionResult:
        """Validate, authorize, time, and execute one tool invocation."""
        started_at = datetime.now(UTC)
        started_perf = time.perf_counter()

        if budget is not None and not budget.consume():
            return self._finish_failure(
                tool_name=tool_name,
                arguments=arguments,
                agent_name=agent_name,
                trace=trace,
                started_at=started_at,
                started_perf=started_perf,
                status="failed",
                code=ToolErrorCode.CALL_LIMIT_EXCEEDED,
                message="Tool call limit exceeded for this agent run.",
            )

        try:
            tool = self._registry.get(tool_name)
            self._registry.ensure_allowed(tool, agent_name)
        except ToolNotFoundError as exc:
            return self._finish_failure(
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
            )
        except ToolPermissionError as exc:
            return self._finish_failure(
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
            )

        try:
            payload = tool.definition.input_model.model_validate(arguments)
        except ValidationError as exc:
            return self._finish_failure(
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
            )

        try:
            raw_output = await asyncio.wait_for(
                tool.run(payload),
                timeout=tool.definition.timeout_seconds,
            )
            if not isinstance(raw_output, BaseModel):
                raise TypeError("tool output must be a Pydantic model")
            output = tool.definition.output_model.model_validate(
                raw_output.model_dump(mode="python")
            )
        except asyncio.TimeoutError:
            return self._finish_failure(
                tool_name=tool_name,
                arguments=arguments,
                agent_name=agent_name,
                trace=trace,
                started_at=started_at,
                started_perf=started_perf,
                status="timeout",
                code=ToolErrorCode.TIMEOUT,
                message=f"Tool timed out after {tool.definition.timeout_seconds:.3f}s.",
                error_type="TimeoutError",
            )
        except Exception as exc:
            return self._finish_failure(
                tool_name=tool_name,
                arguments=arguments,
                agent_name=agent_name,
                trace=trace,
                started_at=started_at,
                started_perf=started_perf,
                status="failed",
                code=ToolErrorCode.EXECUTION_FAILED,
                message=f"Tool execution failed: {type(exc).__name__}.",
                error_type=type(exc).__name__,
            )

        latency_ms = (time.perf_counter() - started_perf) * 1000.0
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
            )
        return ToolExecutionResult(
            tool_name=tool_name,
            success=True,
            output=output.model_dump(mode="json"),
            latency_ms=latency_ms,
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
            )
        return ToolExecutionResult(
            tool_name=tool_name,
            success=False,
            error_code=code.value,
            error_message=message,
            latency_ms=latency_ms,
        )
