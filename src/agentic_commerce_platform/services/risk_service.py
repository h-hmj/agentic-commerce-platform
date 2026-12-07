"""Deterministic, explainable risk assessment for recommendation results."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Mapping

from agentic_commerce_platform.domain.enums import WorkflowStatus
from agentic_commerce_platform.domain.phase6_models import (
    RiskAssessment,
    RiskCode,
    RiskLevel,
)

__all__ = ["RiskAssessor"]

_HIGH_PRICE = Decimal("1000")


class RiskAssessor:
    """Assess a small set of business risks without a fraud/risk model.

    The assessor is intentionally conservative about its claim: it detects
    explainable conditions such as low stock, empty results, degraded sources,
    and non-compliant marketing copy. It is not a professional risk engine.
    """

    def __init__(self, *, high_price: Decimal = _HIGH_PRICE) -> None:
        self._high_price = high_price

    def assess(self, state: Mapping[str, Any]) -> RiskAssessment:
        """Return a structured risk summary for a workflow state."""
        codes: list[RiskCode] = []
        warnings: list[str] = []
        products = list(state.get("available_products") or [])
        alerts = list(state.get("inventory_alerts") or [])
        unavailable = list(state.get("unavailable_products") or [])
        profile = state.get("user_profile")
        workflow_warnings = set(state.get("warnings") or [])

        if not products:
            codes.append(RiskCode.EMPTY_RESULT)
            warnings.append("no_recommendable_products")
        if alerts:
            codes.append(RiskCode.LOW_STOCK)
            warnings.append("low_stock_products_require_attention")
        if any(product.stock <= 0 for product in unavailable):
            codes.append(RiskCode.MISSING_STOCK)
            warnings.append("some_products_have_no_stock")
        if any(product.price >= self._high_price for product in products):
            codes.append(RiskCode.HIGH_PRICE)
            warnings.append("high_price_products_included")
        if profile is None or getattr(profile, "confidence", 1.0) < 0.3:
            codes.append(RiskCode.INSUFFICIENT_PROFILE)
            warnings.append("profile_confidence_is_low")
        if any("rag" in warning or "retrieval" in warning for warning in workflow_warnings):
            codes.append(RiskCode.RAG_DEGRADED)
            warnings.append("retrieval_degraded")
        if any("llm" in warning for warning in workflow_warnings):
            codes.append(RiskCode.LLM_DEGRADED)
            warnings.append("llm_degraded")
        if any("tool" in warning for warning in workflow_warnings):
            codes.append(RiskCode.TOOL_FAILURE)
            warnings.append("tool_failure_degraded")

        copies = list(state.get("marketing_copies") or [])
        compliance_failed = any(
            getattr(copy, "compliance_passed", True) is False for copy in copies
        )
        if compliance_failed:
            codes.append(RiskCode.APPROVAL_REQUIRED)
            warnings.append("marketing_compliance_requires_approval")

        if compliance_failed:
            level = RiskLevel.HIGH
        elif codes:
            level = RiskLevel.MEDIUM
        else:
            level = RiskLevel.LOW

        status = state.get("workflow_status")
        if status in {WorkflowStatus.FAILED, WorkflowStatus.REJECTED}:
            level = RiskLevel.HIGH

        return RiskAssessment(
            level=level,
            risk_codes=list(dict.fromkeys(codes)),
            warnings=list(dict.fromkeys(warnings)),
            data_source=str(state.get("data_source", "in_memory_demo")),
            requires_approval=compliance_failed,
        )
