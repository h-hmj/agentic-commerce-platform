"""Phase-six rule-grounded recommendation explanations and risk output."""

from __future__ import annotations

from agentic_commerce_platform.domain.phase6_models import RiskLevel
from tests.workflow_helpers import make_request, make_supervisor


async def test_each_product_has_grounded_explanation(test_settings) -> None:
    """Explanations use structured profile/product/retrieval fields only."""
    supervisor = make_supervisor(test_settings)
    response = await supervisor.run(
        make_request(user_id="u-demo-001", query="python", num_items=3),
        request_id="explanation-grounded",
    )

    assert response.products
    assert set(response.explanations) == {
        product.product_id for product in response.products
    }
    for product in response.products:
        explanation = response.explanations[product.product_id]
        assert explanation.product_id == product.product_id
        assert explanation.explanation_source == "rule_based"
        assert explanation.rule_version == "rec-rules-v1"
        profile_tags = {
            *response.agent_results["user_profile_agent"].data.get(
                "preferred_categories", []
            ),
            *response.agent_results["user_profile_agent"].data.get(
                "recent_interests", []
            ),
        }
        assert set(explanation.matched_profile_tags) <= profile_tags
        assert set(explanation.matched_product_tags) <= set(product.tags)
        assert explanation.retrieval_source in {
            None,
            "vector",
            "keyword",
            "fallback",
            "in_memory_demo",
        }


async def test_explanation_failure_does_not_break_recommendation(
    test_settings,
    monkeypatch,
) -> None:
    """A broken explanation builder degrades to warnings, not fake products."""
    supervisor = make_supervisor(test_settings)

    def explode(self, candidate, request):
        raise RuntimeError("explanation builder failed")

    monkeypatch.setattr(
        type(supervisor.agents["recommendation_agent"]),
        "_build_explanation",
        explode,
    )
    response = await supervisor.run(
        make_request(user_id="u-demo-001", query="python", num_items=2),
        request_id="explanation-failure",
    )

    assert response.products
    assert "explanation_generation_failed" in response.warnings
    assert response.explanations == {}
    assert response.status.value in {"success", "partial_success"}


async def test_risk_output_has_codes_warnings_and_source(test_settings) -> None:
    """Risk output is structured and explicit about its demo provenance."""
    supervisor = make_supervisor(test_settings)
    response = await supervisor.run(
        make_request(user_id="u-demo-001", query="python", num_items=3),
        request_id="risk-output",
    )

    assert response.risk_assessment is not None
    assert response.risk_assessment.level in {
        RiskLevel.LOW,
        RiskLevel.MEDIUM,
        RiskLevel.HIGH,
    }
    assert response.risk_assessment.data_source == "in_memory_demo"
    assert isinstance(response.risk_assessment.risk_codes, list)
    assert isinstance(response.risk_assessment.warnings, list)
    assert response.risk_assessment.requires_approval is False
