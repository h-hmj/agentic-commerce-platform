"""Human-in-the-loop approval API over the in-memory state machine."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends
from pydantic import Field

from agentic_commerce_platform.api.dependencies import get_approval_service
from agentic_commerce_platform.domain.models import ErrorResponse, PlatformModel
from agentic_commerce_platform.domain.phase6_models import (
    ApprovalDecision,
    ApprovalRequest,
    ApprovalStatus,
    RiskLevel,
)
from agentic_commerce_platform.services.approval_service import ApprovalService

__all__ = ["router"]

router = APIRouter(tags=["approvals"])


class ApprovalCreateRequest(PlatformModel):
    """Optional direct approval creation for demos and integration tests."""

    workflow_id: str = Field(min_length=1, max_length=128)
    request_type: str = Field(default="marketing_release", min_length=1, max_length=64)
    target_id: str = Field(default="marketing", min_length=1, max_length=128)
    reason: str = Field(min_length=1, max_length=500)
    proposed_action: str = Field(
        default="publish_marketing_copy",
        min_length=1,
        max_length=200,
    )
    user_id: str | None = Field(default=None, max_length=128)
    risk_level: RiskLevel = RiskLevel.HIGH


_ERROR_RESPONSES = {
    403: {"model": ErrorResponse, "description": "Operator is not authorized."},
    404: {"model": ErrorResponse, "description": "Approval does not exist."},
    409: {"model": ErrorResponse, "description": "Approval state conflict or expiry."},
    422: {"model": ErrorResponse, "description": "Invalid request payload."},
}


@router.post(
    "/approvals",
    response_model=ApprovalRequest,
    status_code=201,
    summary="Create a pending approval request",
    responses=_ERROR_RESPONSES,
)
async def create_approval(
    payload: ApprovalCreateRequest,
    service: Annotated[ApprovalService, Depends(get_approval_service)],
) -> ApprovalRequest:
    """Create a pending request; high-risk decisions still require the API."""
    return service.create(
        workflow_id=payload.workflow_id,
        request_type=payload.request_type,
        target_id=payload.target_id,
        reason=payload.reason,
        proposed_action=payload.proposed_action,
        user_id=payload.user_id,
        risk_level=payload.risk_level,
    )


@router.get(
    "/approvals/{approval_id}",
    response_model=ApprovalRequest,
    summary="Get an approval request",
    responses=_ERROR_RESPONSES,
)
async def get_approval(
    approval_id: str,
    service: Annotated[ApprovalService, Depends(get_approval_service)],
) -> ApprovalRequest:
    """Return the current approval state, applying lazy TTL expiry."""
    return service.get(approval_id)


@router.post(
    "/approvals/{approval_id}/approve",
    response_model=ApprovalRequest,
    summary="Approve a pending request",
    responses=_ERROR_RESPONSES,
)
async def approve(
    approval_id: str,
    decision: ApprovalDecision,
    service: Annotated[ApprovalService, Depends(get_approval_service)],
) -> ApprovalRequest:
    """Approve exactly once with an explicit demo reviewer identity."""
    return service.decide(
        approval_id,
        status=ApprovalStatus.APPROVED,
        operator_id=decision.operator_id,
        reason=decision.reason,
    )


@router.post(
    "/approvals/{approval_id}/reject",
    response_model=ApprovalRequest,
    summary="Reject a pending request",
    responses=_ERROR_RESPONSES,
)
async def reject(
    approval_id: str,
    decision: ApprovalDecision,
    service: Annotated[ApprovalService, Depends(get_approval_service)],
) -> ApprovalRequest:
    """Reject exactly once with an explicit demo reviewer identity."""
    return service.decide(
        approval_id,
        status=ApprovalStatus.REJECTED,
        operator_id=decision.operator_id,
        reason=decision.reason,
    )
