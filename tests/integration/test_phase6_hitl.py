"""Phase-six HITL: real LangGraph interrupt, approval state, and resume."""

from __future__ import annotations

import asyncio

from agentic_commerce_platform.domain.agent_models import MarketingCopy, MarketingOutput
from agentic_commerce_platform.domain.enums import (
    MarketingProvider,
    MarketingStyle,
    WorkflowStatus,
)
from agentic_commerce_platform.domain.models import (
    RecommendationContext,
    RecommendationRequest,
)
from agentic_commerce_platform.domain.phase6_models import ApprovalStatus
from agentic_commerce_platform.infrastructure.approvals.in_memory import (
    InMemoryApprovalStore,
)
from agentic_commerce_platform.services.approval_service import ApprovalService
from tests.workflow_helpers import (
    FixedResultAgent,
    agent_result,
    make_request,
    make_supervisor,
)


def _poor_marketing_agent() -> FixedResultAgent:
    copy = MarketingCopy(
        product_id="p-001",
        copy="绝对最好的商品，100% 有效",
        style=MarketingStyle.VALUE,
        compliance_passed=False,
        warnings=["prohibited_term"],
        provider=MarketingProvider.RULE_BASED,
    )
    output = MarketingOutput(
        copies=[copy],
        style=MarketingStyle.VALUE,
        degraded=False,
    )
    return FixedResultAgent(
        "marketing_agent",
        agent_result(
            "marketing_agent",
            success=True,
            data=output.model_dump(mode="json"),
        ),
    )


async def test_low_risk_workflow_does_not_require_approval(test_settings) -> None:
    """Normal recommendations still complete automatically with HITL enabled."""
    settings = test_settings.model_copy(update={"hitl_enabled": True})
    supervisor = make_supervisor(settings)

    response = await supervisor.run(
        make_request(user_id="u-demo-001", query="python", num_items=2),
        request_id="hitl-low-risk",
    )

    assert response.workflow_status is WorkflowStatus.SUCCESS
    assert response.approval_required is False
    assert response.approval_status is ApprovalStatus.NOT_REQUIRED
    assert response.risk_assessment is not None
    assert response.risk_assessment.level.value in {"low", "medium"}


async def test_demo_flag_triggers_real_approval_path(test_settings) -> None:
    """The frontend demo flag triggers the real HITL gate without fake state."""
    settings = test_settings.model_copy(update={"hitl_enabled": True})
    supervisor = make_supervisor(settings)
    request = RecommendationRequest(
        user_id="u-demo-001",
        num_items=2,
        context=RecommendationContext(
            keywords=["python"],
            demo_high_risk=True,
        ),
    )
    pending = await supervisor.run(request, request_id="demo-flag-hitl")

    assert pending.workflow_status is WorkflowStatus.PENDING_APPROVAL
    assert pending.approval_required is True
    assert pending.approval_status is ApprovalStatus.PENDING
    assert "demo_high_risk_marketing_copy" in pending.warnings


async def test_high_risk_workflow_pauses_and_approval_resumes(test_settings) -> None:
    """The graph pauses at a checkpoint, then resumes after a stored approval."""
    settings = test_settings.model_copy(update={"hitl_enabled": True})
    supervisor = make_supervisor(
        settings,
        agent_overrides={"marketing_agent": _poor_marketing_agent()},
    )

    pending = await supervisor.run(
        make_request(user_id="u-demo-001", query="python", num_items=2),
        request_id="hitl-approve",
    )
    assert pending.workflow_status is WorkflowStatus.PENDING_APPROVAL
    assert pending.approval_required is True
    assert pending.approval_id
    assert pending.status.value == "pending_approval"
    assert pending.approval_status is ApprovalStatus.PENDING
    assert pending.products
    assert pending.risk_assessment is not None
    assert "approval_required" in {
        code.value for code in pending.risk_assessment.risk_codes
    }

    supervisor.approval_service.decide(  # type: ignore[union-attr]
        pending.approval_id,
        status=ApprovalStatus.APPROVED,
        operator_id="demo-reviewer",
        reason="copy reviewed",
    )
    resumed = await supervisor.resume_workflow("hitl-approve")

    assert resumed.workflow_status is WorkflowStatus.PARTIAL_SUCCESS
    assert resumed.approval_status is ApprovalStatus.APPROVED
    assert resumed.products
    assert "high_risk_copy_approved_by_human" in resumed.warnings
    assert supervisor.get_response("hitl-approve") is not None


async def test_rejected_workflow_keeps_intermediate_products(test_settings) -> None:
    """Rejection ends safely while retaining already computed products."""
    settings = test_settings.model_copy(update={"hitl_enabled": True})
    supervisor = make_supervisor(
        settings,
        agent_overrides={"marketing_agent": _poor_marketing_agent()},
    )
    pending = await supervisor.run(
        make_request(user_id="u-demo-001", query="python", num_items=2),
        request_id="hitl-reject",
    )
    supervisor.approval_service.decide(  # type: ignore[union-attr]
        pending.approval_id,
        status=ApprovalStatus.REJECTED,
        operator_id="demo-reviewer",
        reason="prohibited claim",
    )
    rejected = await supervisor.resume_workflow("hitl-reject")

    assert rejected.workflow_status is WorkflowStatus.REJECTED
    assert rejected.approval_status is ApprovalStatus.REJECTED
    assert rejected.products
    assert rejected.errors == ["approval_rejected"]


async def test_expired_approval_cannot_continue(test_settings) -> None:
    """An expired approval resumes to a failed state, never success."""
    settings = test_settings.model_copy(update={"hitl_enabled": True})
    store = InMemoryApprovalStore(ttl_seconds=1, reviewer_ids={"demo-reviewer"})
    approval_service = ApprovalService(store, reviewer_ids={"demo-reviewer"})
    supervisor = make_supervisor(
        settings,
        agent_overrides={"marketing_agent": _poor_marketing_agent()},
        approval_service=approval_service,
    )
    pending = await supervisor.run(
        make_request(user_id="u-demo-001", query="python", num_items=2),
        request_id="hitl-expired",
    )
    await asyncio.sleep(1.1)
    expired = await supervisor.resume_workflow(pending.request_id)

    assert expired.approval_status is ApprovalStatus.EXPIRED
    assert expired.workflow_status is WorkflowStatus.FAILED
    assert "approval_expired" in expired.errors
