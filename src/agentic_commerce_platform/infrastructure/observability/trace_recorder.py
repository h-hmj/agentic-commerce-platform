"""Failure-isolated trace construction and recording."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from agentic_commerce_platform.domain.trace_models import (
    AgentExecutionTrace,
    ToolCallTrace,
)
from agentic_commerce_platform.infrastructure.observability.summaries import (
    summarize_payload,
)
from agentic_commerce_platform.infrastructure.observability.trace_store import (
    InMemoryTraceStore,
)

__all__ = ["TraceRecorder"]

logger = logging.getLogger(__name__)


class TraceRecorder:
    """Create traces and tools calls without ever failing the main workflow."""

    def __init__(
        self,
        store: InMemoryTraceStore,
        *,
        logger_instance: logging.Logger | None = None,
    ) -> None:
        """Inject the trace store and optional logger."""
        self._store = store
        self._logger = logger_instance or logger

    def start_agent(
        self,
        *,
        agent_name: str,
        request_id: str | None,
        user_id: str | None,
        input_summary: Any,
        used_mock_llm: bool,
        used_real_llm: bool,
        data_source: str | None = None,
    ) -> AgentExecutionTrace | None:
        """Create a trace, returning ``None`` if trace construction fails."""
        try:
            now = datetime.now(UTC)
            return AgentExecutionTrace(
                trace_id=uuid4().hex,
                workflow_id=request_id,
                user_id=user_id,
                agent_name=agent_name,
                started_at=now,
                ended_at=now,
                latency_ms=0.0,
                input_summary=summarize_payload(input_summary),
                status="running",
                used_mock_llm=used_mock_llm,
                used_real_llm=used_real_llm,
                data_source=data_source,
            )
        except Exception:
            self._logger.warning("agent_trace_start_failed", exc_info=True)
            return None

    def finish_agent(
        self,
        trace: AgentExecutionTrace | None,
        *,
        status: str,
        output_summary: Any,
        latency_ms: float,
        error_type: str | None = None,
        error_message: str | None = None,
        warnings: list[str] | None = None,
        data_source: str | None = None,
    ) -> None:
        """Finalize and store a trace; failures are logged and swallowed."""
        if trace is None:
            return
        try:
            finished = trace.model_copy(
                update={
                    "ended_at": datetime.now(UTC),
                    "latency_ms": max(0.0, latency_ms),
                    "output_summary": summarize_payload(output_summary),
                    "status": status,
                    "error_type": error_type,
                    "error_message": (
                        summarize_payload(error_message)
                        if error_message is not None
                        else None
                    ),
                    "warnings": list(dict.fromkeys(warnings or trace.warnings)),
                    "data_source": data_source or trace.data_source,
                }
            )
            self._store.put(finished)
            self._logger.info(
                "agent_trace",
                extra={
                    "trace_id": finished.trace_id,
                    "agent_name": finished.agent_name,
                    "workflow_id": finished.workflow_id,
                    "trace_status": finished.status,
                    "duration_ms": round(finished.latency_ms, 2),
                    "tool_call_count": len(finished.tool_calls),
                },
            )
        except Exception:
            self._logger.warning("agent_trace_finish_failed", exc_info=True)

    def record_tool_call(
        self,
        trace: AgentExecutionTrace | None,
        *,
        tool_name: str,
        arguments_summary: Any,
        output_summary: Any,
        started_at: datetime,
        ended_at: datetime,
        latency_ms: float,
        status: str,
        error_type: str | None = None,
        error_message: str | None = None,
        warnings: list[str] | None = None,
    ) -> None:
        """Append a bounded tool call summary to the parent agent trace."""
        if trace is None:
            return
        try:
            call = ToolCallTrace(
                tool_name=tool_name,
                arguments_summary=summarize_payload(arguments_summary),
                output_summary=summarize_payload(output_summary),
                started_at=started_at,
                ended_at=ended_at,
                latency_ms=max(0.0, latency_ms),
                status=status,
                error_type=error_type,
                error_message=(
                    summarize_payload(error_message)
                    if error_message is not None
                    else None
                ),
                warnings=list(warnings or []),
            )
            trace.tool_calls.append(call)
        except Exception:
            self._logger.warning("tool_trace_record_failed", exc_info=True)
