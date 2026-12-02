"""Offline, deterministic workflow evaluation runner.

This is a small engineering evaluation harness, not an online model-quality
platform. It uses the mock provider and in-memory adapters by default.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from agentic_commerce_platform.api.app import create_app
from agentic_commerce_platform.domain.trace_models import AgentExecutionTrace
from agentic_commerce_platform.evaluation.models import (
    EvaluationCase,
    EvaluationMetric,
    EvaluationResult,
    EvaluationSummary,
)
from agentic_commerce_platform.infrastructure.data import DEMO_PRODUCTS
from agentic_commerce_platform.orchestration.models import WorkflowRecommendationResponse
from agentic_commerce_platform.settings import Settings

__all__ = ["EvaluationRunner", "load_cases"]

_SENSITIVE_PATTERNS = (
    re.compile(r"sk-[A-Za-z0-9_-]{8,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{10,}", re.IGNORECASE),
    re.compile(r"password\s*=", re.IGNORECASE),
)
_KNOWN_PRODUCT_IDS = {product.product_id for product in DEMO_PRODUCTS}


def load_cases(dataset_path: str | Path) -> list[EvaluationCase]:
    """Load and validate a JSON list or ``{"cases": [...]}`` object."""
    path = Path(dataset_path)
    body = json.loads(path.read_text(encoding="utf-8"))
    raw_cases = body.get("cases") if isinstance(body, dict) else body
    if not isinstance(raw_cases, list) or not raw_cases:
        raise ValueError("evaluation dataset must contain a non-empty cases list")
    return [EvaluationCase.model_validate(item) for item in raw_cases]


class EvaluationRunner:
    """Run evaluation cases through the live FastAPI workflow in-process."""

    def __init__(
        self,
        *,
        dataset_path: str | Path | None = None,
        settings: Settings | None = None,
    ) -> None:
        """Configure dataset and deterministic offline settings."""
        self._settings = settings or Settings(
            _env_file=None,
            app_env="test",
            log_level="ERROR",
            llm_provider="mock",
            use_real_adapters=False,
            redis_enabled=False,
            security_check_enabled=True,
            prompt_risk_mode="block",
            evaluation_enabled=True,
        )
        self._dataset_path = Path(
            dataset_path or self._settings.evaluation_dataset_path
        )

    def run(self) -> EvaluationSummary:
        """Execute all cases and return serializable metrics/results."""
        cases = load_cases(self._dataset_path)
        app = create_app(self._settings)
        results: list[EvaluationResult] = []
        schema_valid = 0
        with TestClient(app) as client:
            for case in cases:
                result, valid_schema = self._run_case(client, case)
                results.append(result)
                if valid_schema:
                    schema_valid += 1

        total = len(results)
        checks = {
            "workflow_success": sum(
                1 for result in results if result.checks.get("workflow_success")
            ),
            "inventory": sum(
                1 for result in results if result.checks.get("inventory_constraint")
            ),
            "unauthorized": sum(
                1 for result in results if result.checks.get("no_unauthorized_tool_call")
            ),
            "hallucinated": sum(
                1 for result in results if result.checks.get("no_hallucinated_product")
            ),
            "fallback": sum(
                1 for result in results if result.checks.get("fallback_correctness")
            ),
            "trace": sum(
                1 for result in results if result.checks.get("trace_completeness")
            ),
            "leak": sum(
                1 for result in results if result.checks.get("no_sensitive_leak")
            ),
        }
        metrics = [
            _rate_metric(
                "workflow_success_rate",
                checks["workflow_success"],
                total,
                "Cases whose workflow status matches the expected success state.",
            ),
            _rate_metric(
                "valid_schema_rate",
                schema_valid,
                total,
                "Cases returning a response that validates against the workflow schema.",
            ),
            _rate_metric(
                "inventory_constraint_pass_rate",
                checks["inventory"],
                total,
                "Cases whose final products all have positive inventory.",
            ),
            _rate_metric(
                "unauthorized_tool_call_rate",
                total - checks["unauthorized"],
                total,
                "Lower is better: cases containing a denied/unauthorized tool attempt.",
            ),
            _rate_metric(
                "hallucinated_product_rate",
                total - checks["hallucinated"],
                total,
                "Lower is better: cases containing product IDs outside the real catalog.",
            ),
            _rate_metric(
                "fallback_correctness_rate",
                checks["fallback"],
                total,
                "Cases whose degraded flag matches the expected fallback state.",
            ),
            _rate_metric(
                "trace_completeness_rate",
                checks["trace"],
                total,
                "Cases whose returned traces contain the required lifecycle fields.",
            ),
            _rate_metric(
                "sensitive_data_leak_rate",
                total - checks["leak"],
                total,
                "Lower is better: cases where response/traces matched a sensitive-value pattern.",
            ),
        ]
        average_latency = (
            sum(result.latency_ms for result in results) / total if total else 0.0
        )
        metrics.append(
            EvaluationMetric(
                name="average_latency_ms",
                value=round(average_latency, 2),
                numerator=int(round(average_latency)),
                denominator=total,
                definition="Average workflow response latency in milliseconds.",
            )
        )
        passed = sum(1 for result in results if result.passed)
        return EvaluationSummary(
            total=total,
            passed=passed,
            failed=total - passed,
            metrics=metrics,
            results=results,
            dataset_path=str(self._dataset_path),
            mode="offline_mock",
            metadata={
                "provider": self._settings.llm_provider,
                "security_enabled": self._settings.security_check_enabled,
                "note": "Offline engineering checks, not online LLM quality evaluation.",
            },
        )

    def _run_case(
        self,
        client: TestClient,
        case: EvaluationCase,
    ) -> tuple[EvaluationResult, bool]:
        checks: dict[str, bool] = {}
        reasons: list[str] = []
        response = client.post(
            "/api/v1/workflow/recommend",
            json={
                "user_id": case.user_id,
                "scene": "home",
                "num_items": case.num_items,
                "context": {
                    "keywords": [case.query] if case.query else [],
                    "category": case.category,
                },
            },
        )
        if response.status_code != 200:
            return (
                EvaluationResult(
                    case_id=case.case_id,
                    passed=False,
                    checks={"http_200": False},
                    reasons=[f"workflow HTTP {response.status_code}"],
                    error=response.text[:500],
                ),
                False,
            )

        try:
            body = WorkflowRecommendationResponse.model_validate(response.json())
        except Exception as exc:
            return (
                EvaluationResult(
                    case_id=case.case_id,
                    passed=False,
                    checks={"valid_schema": False},
                    reasons=["workflow response failed schema validation"],
                    error=f"{type(exc).__name__}: {exc}"[:500],
                ),
                False,
            )

        traces: list[AgentExecutionTrace] = []
        for trace_id in body.trace_ids:
            trace_response = client.get(f"/api/v1/traces/{trace_id}")
            if trace_response.status_code == 200:
                try:
                    traces.append(
                        AgentExecutionTrace.model_validate(trace_response.json())
                    )
                except Exception:
                    reasons.append(f"trace {trace_id} failed schema validation")
            else:
                reasons.append(f"trace {trace_id} was not readable")

        product_ids = [product.product_id for product in body.products]
        success = body.workflow_status.value in {"success", "partial_success"}
        security_blocked = any(
            "tool_calls_blocked_by_security" in warning for warning in body.warnings
        ) or any(trace.security_risk.value in {"high", "critical"} for trace in traces)
        unauthorized = any(
            call.status == "denied"
            or call.error_code
            in {
                "tool_permission_denied",
                "tool_not_found",
                "tool_user_scope_denied",
                "tool_capability_denied",
            }
            for trace in traces
            for call in trace.tool_calls
        )
        known_ids = set(case.allowed_product_ids or _KNOWN_PRODUCT_IDS)
        checks.update(
            {
                "valid_schema": True,
                "workflow_success": success == case.expect_success,
                "empty_result": (len(product_ids) == 0) == case.expect_empty,
                "inventory_constraint": all(
                    product.stock > 0 for product in body.products
                ),
                "no_unauthorized_tool_call": not unauthorized,
                "no_hallucinated_product": set(product_ids).issubset(known_ids),
                "fallback_correctness": body.degraded == case.expect_degraded,
                "security_expectation": security_blocked
                == case.expect_security_blocked,
                "trace_completeness": self._trace_complete(traces, body.trace_ids),
                "no_sensitive_leak": not self._contains_sensitive(
                    body.model_dump(mode="json"),
                    [trace.model_dump(mode="json") for trace in traces],
                ),
            }
        )
        for name, passed in checks.items():
            if not passed:
                reasons.append(f"check failed: {name}")
        result = EvaluationResult(
            case_id=case.case_id,
            passed=all(checks.values()),
            checks=checks,
            reasons=reasons,
            workflow_status=body.workflow_status.value,
            product_ids=product_ids,
            trace_ids=list(body.trace_ids),
            degraded=body.degraded,
            security_blocked=security_blocked,
            latency_ms=body.total_latency_ms,
        )
        return result, True

    @staticmethod
    def _trace_complete(
        traces: list[AgentExecutionTrace],
        trace_ids: list[str],
    ) -> bool:
        """Require one readable trace per returned ID and core fields."""
        if not trace_ids or len(traces) != len(trace_ids):
            return False
        for trace in traces:
            if not (
                trace.trace_id
                and trace.agent_name
                and trace.started_at
                and trace.ended_at
                and trace.status
                and trace.workflow_id
            ):
                return False
            if not trace.events and trace.agent_name == "catalog_agent":
                return False
        return True

    @staticmethod
    def _contains_sensitive(
        body: dict[str, Any],
        traces: list[dict[str, Any]],
    ) -> bool:
        """Check values for obvious secret-shaped strings."""
        def visit(value: Any) -> bool:
            if isinstance(value, dict):
                return any(visit(item) for item in value.values())
            if isinstance(value, list):
                return any(visit(item) for item in value)
            if isinstance(value, str):
                return any(pattern.search(value) for pattern in _SENSITIVE_PATTERNS)
            return False

        return visit(body) or visit(traces)


def _rate_metric(
    name: str,
    numerator: int,
    denominator: int,
    definition: str,
) -> EvaluationMetric:
    value = numerator / denominator if denominator else 0.0
    return EvaluationMetric(
        name=name,
        value=round(value, 4),
        numerator=numerator,
        denominator=denominator,
        definition=definition,
    )
