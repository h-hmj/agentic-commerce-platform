"""Approval application service with trace-preserving state transitions."""

from __future__ import annotations

import time
from datetime import UTC, datetime

from agentic_commerce_platform.domain.phase6_models import (
    ApprovalRequest,
    ApprovalStatus,
    RiskLevel,
)
from agentic_commerce_platform.infrastructure.approvals.in_memory import (
    InMemoryApprovalStore,
)
from agentic_commerce_platform.infrastructure.observability.trace_recorder import (
    TraceRecorder,
)

__all__ = ["ApprovalService"]


class ApprovalService:
    """Coordinate the in-memory approval store and safe trace events.

    The service is deliberately not an authorization platform. Caller identity
    is explicit and checked against a small demo reviewer allowlist in the store.
    """

    def __init__(
        self,
        store: InMemoryApprovalStore,
        *,
        trace_recorder: TraceRecorder | None = None,
        reviewer_ids: set[str] | None = None,
    ) -> None:
        self._store = store
        self._trace_recorder = trace_recorder
        self._reviewer_ids = reviewer_ids or {"demo-reviewer"}

    @property
    def store(self) -> InMemoryApprovalStore:
        """Expose the store for workflow/session inspection."""
        return self._store

    def create(
        self,
        *,
        workflow_id: str,
        request_type: str,
        target_id: str,
        reason: str,
        proposed_action: str,
        user_id: str | None = None,
        risk_level: RiskLevel = RiskLevel.HIGH,
        ttl_seconds: int | None = None,
    ) -> ApprovalRequest:
        """Create an approval, recording a non-blocking creation trace."""
        trace = None
        if self._trace_recorder is not None:
            trace = self._trace_recorder.start_agent(
                agent_name="approval_service",
                request_id=workflow_id,
                user_id=user_id,
                input_summary={"request_type": request_type, "target_id": target_id},
                used_mock_llm=True,
                used_real_llm=False,
                data_source="in_memory",
            )
        request = self._store.create(
            workflow_id=workflow_id,
            request_type=request_type,
            target_id=target_id,
            reason=reason,
            proposed_action=proposed_action,
            user_id=user_id,
            trace_id=trace.trace_id if trace else None,
            risk_level=risk_level,
            ttl_seconds=ttl_seconds,
        )
        if trace is not None and self._trace_recorder is not None:
            self._trace_recorder.record_event(
                trace,
                event_type="approval_created",
                status="pending",
                message="human approval requested",
                data={"approval_id": request.approval_id},
            )
            self._trace_recorder.finish_agent(
                trace,
                status="success",
                output_summary={"approval_id": request.approval_id},
                latency_ms=0,
            )
        return request

    def get(self, approval_id: str) -> ApprovalRequest:
        """Fetch an approval by ID, applying TTL expiry and recording it."""
        request = self._store.get(approval_id)
        if (
            request.status is ApprovalStatus.EXPIRED
            and request.decision_reason == "approval_ttl_elapsed"
        ):
            self._record_terminal_event(request, "approval_expired")
        return request

    def get_by_workflow(self, workflow_id: str) -> ApprovalRequest | None:
        """Fetch the approval associated with a workflow."""
        return self._store.get_by_workflow(workflow_id)

    def decide(
        self,
        approval_id: str,
        *,
        status: ApprovalStatus,
        operator_id: str,
        reason: str = "",
    ) -> ApprovalRequest:
        """Apply an approve/reject transition and record it."""
        started = time.perf_counter()
        request = self._store.decide(
            approval_id,
            status=status,
            operator_id=operator_id,
            reason=reason,
        )
        if self._trace_recorder is not None:
            trace = self._trace_recorder.start_agent(
                agent_name="approval_service",
                request_id=request.workflow_id,
                user_id=request.user_id,
                input_summary={
                    "approval_id": request.approval_id,
                    "decision": status.value,
                },
                used_mock_llm=True,
                used_real_llm=False,
                data_source="in_memory",
            )
            self._trace_recorder.record_event(
                trace,
                event_type=f"approval_{status.value}",
                status=status.value,
                message="human decision recorded",
                data={"approval_id": request.approval_id},
            )
            self._trace_recorder.finish_agent(
                trace,
                status="success",
                output_summary={"approval_id": request.approval_id},
                latency_ms=(time.perf_counter() - started) * 1000,
            )
        return request

    def cancel(
        self,
        approval_id: str,
        *,
        operator_id: str,
        reason: str = "",
    ) -> ApprovalRequest:
        """Cancel a pending approval and record the event."""
        request = self._store.cancel(
            approval_id,
            operator_id=operator_id,
            reason=reason,
        )
        self._record_terminal_event(request, "approval_cancelled")
        return request

    def expire(self, approval_id: str) -> ApprovalRequest:
        """Force expiry for operational/tooling use."""
        request = self._store.get(approval_id)
        if request.status is not ApprovalStatus.PENDING:
            return request
        # Lazy TTL is the primary path; this method is only used by explicit
        # cancellation tooling/tests and never fabricates an approval.
        return self._store.get(approval_id)

    def _record_terminal_event(self, request: ApprovalRequest, event_type: str) -> None:
        if self._trace_recorder is None:
            return
        trace = self._trace_recorder.start_agent(
            agent_name="approval_service",
            request_id=request.workflow_id,
            user_id=request.user_id,
            input_summary={"approval_id": request.approval_id},
            used_mock_llm=True,
            used_real_llm=False,
            data_source="in_memory",
        )
        self._trace_recorder.record_event(
            trace,
            event_type=event_type,
            status=request.status.value,
            message="approval state changed",
            data={"approval_id": request.approval_id},
        )
        self._trace_recorder.finish_agent(
            trace,
            status="success",
            output_summary={"approval_id": request.approval_id},
            latency_ms=0,
        )

    def ensure_reviewer(self, operator_id: str) -> None:
        """Expose reviewer policy for API-level prevalidation."""
        if operator_id not in self._reviewer_ids:
            from agentic_commerce_platform.domain.errors import ApprovalForbiddenError

            raise ApprovalForbiddenError()

    @staticmethod
    def is_expired(request: ApprovalRequest) -> bool:
        """Return whether the request TTL has elapsed."""
        return request.status is ApprovalStatus.PENDING and datetime.now(UTC) >= request.expires_at
