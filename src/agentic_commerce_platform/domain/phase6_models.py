"""Phase-six contracts for approvals, explanations, and risk assessment."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Literal

from pydantic import Field, model_validator

from agentic_commerce_platform.domain.models import PlatformModel

__all__ = [
    "ApprovalDecision",
    "ApprovalRequest",
    "ApprovalStatus",
    "ProductExplanation",
    "RiskAssessment",
    "RiskCode",
    "RiskLevel",
]


class ApprovalStatus(StrEnum):
    """State machine status for a human approval request."""

    NOT_REQUIRED = "not_required"
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CANCELLED = "cancelled"


class RiskLevel(StrEnum):
    """Stable risk levels used by explanations and HITL."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class RiskCode(StrEnum):
    """Stable machine-readable risk codes."""

    LOW_STOCK = "low_stock"
    MISSING_STOCK = "missing_stock"
    HIGH_PRICE = "high_price"
    EMPTY_RESULT = "empty_result"
    INSUFFICIENT_PROFILE = "insufficient_profile"
    RAG_DEGRADED = "rag_degraded"
    LLM_DEGRADED = "llm_degraded"
    TOOL_FAILURE = "tool_failure"
    APPROVAL_REQUIRED = "approval_required"


class ProductExplanation(PlatformModel):
    """Rule-grounded explanation for one recommended product.

    The fields are derived from structured profile/product/retrieval data. The
    LLM is not allowed to supply facts here.
    """

    product_id: str = Field(min_length=1, max_length=64)
    reasons: list[str] = Field(default_factory=list, max_length=10)
    matched_profile_tags: list[str] = Field(default_factory=list, max_length=10)
    matched_product_tags: list[str] = Field(default_factory=list, max_length=10)
    price_reason: str = Field(min_length=1, max_length=200)
    inventory_reason: str = Field(min_length=1, max_length=200)
    retrieval_source: str | None = Field(default=None, max_length=64)
    retrieval_score: float | None = Field(
        default=None,
        ge=0.0,
        le=1.0,
        description="Semantic retrieval score when the catalog path supplied one.",
    )
    rule_version: str = Field(default="rec-rules-v1", min_length=1, max_length=32)
    explanation_source: Literal["rule_based"] = "rule_based"


class RiskAssessment(PlatformModel):
    """Structured risk summary; not a professional risk-control model."""

    level: RiskLevel = RiskLevel.LOW
    risk_codes: list[RiskCode] = Field(default_factory=list, max_length=20)
    warnings: list[str] = Field(default_factory=list, max_length=20)
    data_source: str = Field(default="in_memory_demo", min_length=1, max_length=64)
    requires_approval: bool = False
    approval_id: str | None = Field(default=None, max_length=128)

class ApprovalRequest(PlatformModel):
    """Approval record. It deliberately stores no raw sensitive prompt."""

    approval_id: str = Field(min_length=1, max_length=128)
    workflow_id: str = Field(min_length=1, max_length=128)
    trace_id: str | None = Field(default=None, max_length=128)
    user_id: str | None = Field(default=None, max_length=128)
    request_type: str = Field(min_length=1, max_length=64)
    target_id: str = Field(min_length=1, max_length=128)
    reason: str = Field(min_length=1, max_length=500)
    risk_level: RiskLevel = RiskLevel.HIGH
    proposed_action: str = Field(min_length=1, max_length=200)
    status: ApprovalStatus = ApprovalStatus.PENDING
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime
    decided_at: datetime | None = None
    decided_by: str | None = Field(default=None, max_length=128)
    decision_reason: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_timestamps(self) -> ApprovalRequest:
        """Ensure an approval expires after creation and decisions are truthful."""
        if self.expires_at <= self.created_at:
            raise ValueError("expires_at must be after created_at")
        if self.status is ApprovalStatus.PENDING:
            if self.decided_at is not None or self.decided_by is not None:
                raise ValueError("pending approval cannot have a decision")
        elif self.status in {ApprovalStatus.APPROVED, ApprovalStatus.REJECTED}:
            if self.decided_at is None or self.decided_by is None:
                raise ValueError("decided approval requires operator and time")
        return self


class ApprovalDecision(PlatformModel):
    """Input payload for an approve/reject action."""

    operator_id: str = Field(min_length=1, max_length=128)
    reason: str = Field(default="", max_length=500)
