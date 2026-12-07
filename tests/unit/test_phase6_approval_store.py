"""Phase-six approval state machine and TTL tests."""

from __future__ import annotations

import time

import pytest

from agentic_commerce_platform.domain.errors import (
    ApprovalConflictError,
    ApprovalExpiredError,
    ApprovalForbiddenError,
    ApprovalNotFoundError,
)
from agentic_commerce_platform.domain.phase6_models import ApprovalStatus
from agentic_commerce_platform.infrastructure.approvals.in_memory import (
    InMemoryApprovalStore,
)


def _store(ttl: int = 1800) -> InMemoryApprovalStore:
    return InMemoryApprovalStore(ttl_seconds=ttl, reviewer_ids={"demo-reviewer"})


def _create(store: InMemoryApprovalStore, workflow_id: str = "wf-1"):
    return store.create(
        workflow_id=workflow_id,
        request_type="marketing_release",
        target_id="p-001",
        reason="test",
        proposed_action="publish_marketing_copy",
    )


def test_pending_can_only_move_to_a_terminal_state_once() -> None:
    store = _store()
    request = _create(store)
    assert request.status is ApprovalStatus.PENDING
    assert store.get_by_workflow("wf-1") == request

    approved = store.decide(
        request.approval_id,
        status=ApprovalStatus.APPROVED,
        operator_id="demo-reviewer",
        reason="ok",
    )
    assert approved.status is ApprovalStatus.APPROVED
    assert approved.decided_by == "demo-reviewer"

    with pytest.raises(ApprovalConflictError):
        store.decide(
            request.approval_id,
            status=ApprovalStatus.REJECTED,
            operator_id="demo-reviewer",
        )


def test_rejected_cannot_become_approved() -> None:
    store = _store()
    request = _create(store, "wf-reject")
    store.decide(
        request.approval_id,
        status=ApprovalStatus.REJECTED,
        operator_id="demo-reviewer",
    )
    with pytest.raises(ApprovalConflictError):
        store.decide(
            request.approval_id,
            status=ApprovalStatus.APPROVED,
            operator_id="demo-reviewer",
        )


def test_unauthorized_operator_is_rejected_without_changing_state() -> None:
    store = _store()
    request = _create(store, "wf-auth")
    with pytest.raises(ApprovalForbiddenError):
        store.decide(
            request.approval_id,
            status=ApprovalStatus.APPROVED,
            operator_id="intruder",
        )
    assert store.get(request.approval_id).status is ApprovalStatus.PENDING


def test_expired_request_cannot_be_approved() -> None:
    store = _store(ttl=1)
    request = _create(store, "wf-expired")
    time.sleep(1.05)
    assert store.get(request.approval_id).status is ApprovalStatus.EXPIRED
    with pytest.raises(ApprovalExpiredError):
        store.decide(
            request.approval_id,
            status=ApprovalStatus.APPROVED,
            operator_id="demo-reviewer",
        )


def test_missing_and_cancelled_states_are_explicit() -> None:
    store = _store()
    with pytest.raises(ApprovalNotFoundError):
        store.get("missing")
    request = _create(store, "wf-cancel")
    cancelled = store.cancel(
        request.approval_id,
        operator_id="demo-reviewer",
        reason="operator cancelled",
    )
    assert cancelled.status is ApprovalStatus.CANCELLED
    with pytest.raises(ApprovalConflictError):
        store.decide(
            request.approval_id,
            status=ApprovalStatus.APPROVED,
            operator_id="demo-reviewer",
        )
