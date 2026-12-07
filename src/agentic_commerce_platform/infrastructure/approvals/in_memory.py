"""Thread-safe in-memory approval state machine.

The store is intentionally process-local. Restarting the API/MCP process loses
all approvals; this is a demo boundary, not a durable workflow system.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from threading import RLock
from uuid import uuid4

from agentic_commerce_platform.domain.errors import (
    ApprovalConflictError,
    ApprovalExpiredError,
    ApprovalForbiddenError,
    ApprovalNotFoundError,
)
from agentic_commerce_platform.domain.phase6_models import (
    ApprovalRequest,
    ApprovalStatus,
    RiskLevel,
)

__all__ = ["InMemoryApprovalStore"]


class InMemoryApprovalStore:
    """Store approvals with explicit TTL and state transitions."""

    def __init__(
        self,
        *,
        ttl_seconds: int = 1800,
        reviewer_ids: set[str] | None = None,
    ) -> None:
        if ttl_seconds < 1:
            raise ValueError("ttl_seconds must be positive")
        self._ttl = timedelta(seconds=ttl_seconds)
        self._reviewer_ids = set(reviewer_ids or {"demo-reviewer"})
        self._requests: dict[str, ApprovalRequest] = {}
        self._workflow_index: dict[str, str] = {}
        self._lock = RLock()

    def create(
        self,
        *,
        workflow_id: str,
        request_type: str,
        target_id: str,
        reason: str,
        proposed_action: str,
        user_id: str | None = None,
        trace_id: str | None = None,
        risk_level: RiskLevel = RiskLevel.HIGH,
        ttl_seconds: int | None = None,
    ) -> ApprovalRequest:
        """Create a pending approval; repeated pending requests are idempotent."""
        with self._lock:
            existing_id = self._workflow_index.get(workflow_id)
            if existing_id is not None:
                existing = self._expire_if_needed(self._requests[existing_id])
                if existing.status is ApprovalStatus.PENDING:
                    return existing
                if existing.status in {
                    ApprovalStatus.APPROVED,
                    ApprovalStatus.REJECTED,
                }:
                    return existing
            now = datetime.now(UTC)
            request = ApprovalRequest(
                approval_id=f"apr-{uuid4().hex}",
                workflow_id=workflow_id,
                trace_id=trace_id,
                user_id=user_id,
                request_type=request_type,
                target_id=target_id,
                reason=reason,
                risk_level=risk_level,
                proposed_action=proposed_action,
                status=ApprovalStatus.PENDING,
                created_at=now,
                expires_at=now
                + timedelta(seconds=ttl_seconds or int(self._ttl.total_seconds())),
            )
            self._requests[request.approval_id] = request
            self._workflow_index[workflow_id] = request.approval_id
            return request

    def get(self, approval_id: str) -> ApprovalRequest:
        """Return one approval, expiring it lazily."""
        with self._lock:
            request = self._requests.get(approval_id)
            if request is None:
                raise ApprovalNotFoundError()
            return self._expire_if_needed(request)

    def get_by_workflow(self, workflow_id: str) -> ApprovalRequest | None:
        """Return the latest approval for a workflow, if any."""
        with self._lock:
            approval_id = self._workflow_index.get(workflow_id)
            if approval_id is None:
                return None
            return self._expire_if_needed(self._requests[approval_id])

    def decide(
        self,
        approval_id: str,
        *,
        status: ApprovalStatus,
        operator_id: str,
        reason: str = "",
    ) -> ApprovalRequest:
        """Approve or reject a pending request exactly once."""
        if status not in {ApprovalStatus.APPROVED, ApprovalStatus.REJECTED}:
            raise ValueError("decision must be approved or rejected")
        with self._lock:
            request = self._requests.get(approval_id)
            if request is None:
                raise ApprovalNotFoundError()
            request = self._expire_if_needed(request)
            if request.status is ApprovalStatus.EXPIRED:
                raise ApprovalExpiredError()
            if request.status is not ApprovalStatus.PENDING:
                raise ApprovalConflictError(
                    "Approval is not pending.",
                    details={"status": request.status.value},
                )
            if operator_id not in self._reviewer_ids:
                raise ApprovalForbiddenError()
            now = datetime.now(UTC)
            decided = request.model_copy(
                update={
                    "status": status,
                    "decided_at": now,
                    "decided_by": operator_id,
                    "decision_reason": reason or None,
                }
            )
            self._requests[approval_id] = decided
            return decided

    def cancel(self, approval_id: str, *, operator_id: str, reason: str = "") -> ApprovalRequest:
        """Cancel a pending request without treating it as a rejection."""
        with self._lock:
            request = self._requests.get(approval_id)
            if request is None:
                raise ApprovalNotFoundError()
            request = self._expire_if_needed(request)
            if request.status is not ApprovalStatus.PENDING:
                raise ApprovalConflictError(details={"status": request.status.value})
            if operator_id not in self._reviewer_ids:
                raise ApprovalForbiddenError()
            cancelled = request.model_copy(
                update={
                    "status": ApprovalStatus.CANCELLED,
                    "decided_at": datetime.now(UTC),
                    "decided_by": operator_id,
                    "decision_reason": reason or None,
                }
            )
            self._requests[approval_id] = cancelled
            return cancelled

    def _expire_if_needed(self, request: ApprovalRequest) -> ApprovalRequest:
        if request.status is ApprovalStatus.PENDING and datetime.now(UTC) >= request.expires_at:
            expired = request.model_copy(
                update={
                    "status": ApprovalStatus.EXPIRED,
                    "decided_at": datetime.now(UTC),
                    "decided_by": "system",
                    "decision_reason": "approval_ttl_elapsed",
                }
            )
            self._requests[request.approval_id] = expired
            return expired
        return request
