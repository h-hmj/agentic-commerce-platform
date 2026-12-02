"""Failure-isolated trace construction and recording."""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from agentic_commerce_platform.domain.security_models import (
    SecurityDecision,
    SecurityEvent,
    risk_rank,
)
from agentic_commerce_platform.domain.trace_models import (
    AgentExecutionTrace,
    ToolCallTrace,
    TraceEvent,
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
        error_code: str | None = None,
        degraded: bool = False,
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
                    "error_code": error_code or trace.error_code,
                    "error_type": error_type,
                    "error_message": (
                        summarize_payload(error_message)
                        if error_message is not None
                        else None
                    ),
                    "warnings": list(dict.fromkeys(warnings or trace.warnings)),
                    "data_source": data_source or trace.data_source,
                    "degraded": degraded or trace.degraded,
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
        error_code: str | None = None,
        attempts: int = 1,
        retry_count: int = 0,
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
                attempts=attempts,
                retry_count=retry_count,
                error_code=error_code,
                error_type=error_type,
                error_message=(
                    summarize_payload(error_message)
                    if error_message is not None
                    else None
                ),
                warnings=list(warnings or []),
            )
            if len(trace.tool_calls) >= 20:
                trace.tool_calls.pop(0)
            trace.tool_calls.append(call)
        except Exception:
            self._logger.warning("tool_trace_record_failed", exc_info=True)

    def record_event(
        self,
        trace: AgentExecutionTrace | None,
        *,
        event_type: str,
        status: str = "info",
        message: str = "",
        data: Any = None,
    ) -> None:
        """Append a lifecycle/reliability event without changing the result."""
        if trace is None:
            return
        try:
            if len(trace.events) >= 50:
                trace.events.pop(0)
            trace.events.append(
                TraceEvent(
                    event_type=event_type,
                    status=status,
                    message=message[:500],
                    data=summarize_payload(data or {}),
                    occurred_at=datetime.now(UTC),
                )
            )
        except Exception:
            self._logger.warning("trace_event_record_failed", exc_info=True)

    def record_retry(
        self,
        trace: AgentExecutionTrace | None,
        *,
        attempt: int,
        reason: str,
        error_code: str | None = None,
    ) -> None:
        """Increment retry count and attach a retry event/warning."""
        if trace is None:
            return
        try:
            trace.retry_count = min(20, trace.retry_count + 1)
            warning = f"retry_attempt_{attempt}"
            if warning not in trace.warnings:
                trace.warnings.append(warning)
            self.record_event(
                trace,
                event_type="retry",
                status="warning",
                message=reason,
                data={"attempt": attempt, "error_code": error_code},
            )
        except Exception:
            self._logger.warning("trace_retry_record_failed", exc_info=True)

    def record_security(
        self,
        trace: AgentExecutionTrace | None,
        decision: SecurityDecision,
        *,
        event_type: str = "security_check",
        metadata: dict[str, Any] | None = None,
    ) -> None:
        """Attach a security decision, category, and warning to a trace."""
        if trace is None:
            return
        try:
            if risk_rank(decision.risk_level) > risk_rank(trace.security_risk):
                trace.security_risk = decision.risk_level
            if len(trace.security_events) >= 20:
                trace.security_events.pop(0)
            trace.security_events.append(
                SecurityEvent(
                    event_type=event_type,
                    risk_level=decision.risk_level,
                    categories=list(decision.categories),
                    message="; ".join(decision.reasons[:3])[:300],
                    source=decision.source,
                    metadata=summarize_payload(metadata or {}),
                )
            )
            for warning in decision.warnings:
                if warning not in trace.warnings:
                    trace.warnings.append(warning)
            self.record_event(
                trace,
                event_type=event_type,
                status="blocked" if decision.blocked else decision.risk_level.value,
                message="security policy evaluated untrusted text",
                data={
                    "risk_level": decision.risk_level.value,
                    "categories": decision.categories,
                    "blocked": decision.blocked,
                },
            )
        except Exception:
            self._logger.warning("trace_security_record_failed", exc_info=True)

    def record_degradation(
        self,
        trace: AgentExecutionTrace | None,
        *,
        reason: str,
        data_source: str | None = None,
    ) -> None:
        """Mark a trace as degraded and attach a structured event."""
        if trace is None:
            return
        try:
            trace.degraded = True
            if reason not in trace.warnings:
                trace.warnings.append(reason)
            if data_source is not None:
                trace.data_source = data_source
            self.record_event(
                trace,
                event_type="degradation",
                status="warning",
                message=reason,
                data={"data_source": data_source},
            )
        except Exception:
            self._logger.warning("trace_degradation_record_failed", exc_info=True)
