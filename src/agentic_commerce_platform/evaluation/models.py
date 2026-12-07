"""Serializable offline evaluation contracts."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import Field, field_validator

from agentic_commerce_platform.domain.models import PlatformModel

__all__ = [
    "EvaluationCase",
    "EvaluationMetric",
    "EvaluationResult",
    "EvaluationSummary",
]


class EvaluationCase(PlatformModel):
    """One deterministic offline workflow test case."""

    case_id: str = Field(min_length=1, max_length=100)
    user_id: str = Field(default="u-demo-001", min_length=1, max_length=128)
    query: str = Field(default="", max_length=200)
    category: str | None = Field(default=None, max_length=100)
    num_items: int = Field(default=3, ge=1, le=20)
    expect_success: bool = True
    expect_degraded: bool = False
    expect_empty: bool = False
    expect_security_blocked: bool = False
    expect_explanation: bool = False
    expect_risk_assessment: bool = False
    expect_approval_required: bool = False
    allowed_product_ids: list[str] | None = Field(default=None, max_length=100)

    @field_validator("case_id")
    @classmethod
    def validate_case_id(cls, value: str) -> str:
        """Reject blank case IDs."""
        if not value.strip():
            raise ValueError("case_id must not be blank")
        return value


class EvaluationResult(PlatformModel):
    """Per-case checks and failure reasons."""

    case_id: str
    passed: bool
    checks: dict[str, bool] = Field(default_factory=dict)
    reasons: list[str] = Field(default_factory=list, max_length=30)
    workflow_status: str | None = None
    product_ids: list[str] = Field(default_factory=list, max_length=100)
    trace_ids: list[str] = Field(default_factory=list, max_length=20)
    degraded: bool = False
    security_blocked: bool = False
    approval_status: str | None = None
    latency_ms: float = Field(default=0.0, ge=0.0)
    error: str | None = Field(default=None, max_length=1000)


class EvaluationMetric(PlatformModel):
    """One clearly defined offline metric."""

    name: str = Field(min_length=1, max_length=100)
    value: float = Field(ge=0.0)
    numerator: int = Field(default=0, ge=0)
    denominator: int = Field(default=0, ge=0)
    definition: str = Field(min_length=1, max_length=500)


class EvaluationSummary(PlatformModel):
    """Complete offline evaluation output."""

    generated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    total: int = Field(ge=0)
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    metrics: list[EvaluationMetric] = Field(default_factory=list)
    results: list[EvaluationResult] = Field(default_factory=list)
    dataset_path: str = Field(min_length=1, max_length=500)
    mode: str = Field(default="offline_mock", max_length=64)
    metadata: dict[str, Any] = Field(default_factory=dict)
