"""Offline, deterministic workflow evaluation runner.

This is a small engineering evaluation harness, not an online model-quality
platform. It uses the mock provider and in-memory adapters by default.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from agentic_commerce_platform.api.app import create_app
from agentic_commerce_platform.api.composition import build_phase4_resources
from agentic_commerce_platform.domain.errors import (
    ApprovalExpiredError,
    ApprovalForbiddenError,
)
from agentic_commerce_platform.domain.phase6_models import ApprovalStatus
from agentic_commerce_platform.domain.trace_models import AgentExecutionTrace
from agentic_commerce_platform.evaluation.models import (
    EvaluationCase,
    EvaluationMetric,
    EvaluationResult,
    EvaluationSummary,
)
from agentic_commerce_platform.infrastructure.approvals.in_memory import (
    InMemoryApprovalStore,
)
from agentic_commerce_platform.infrastructure.data import DEMO_PRODUCTS
from agentic_commerce_platform.infrastructure.llm import MockLLMProvider
from agentic_commerce_platform.infrastructure.observability.trace_recorder import (
    TraceRecorder,
)
from agentic_commerce_platform.infrastructure.observability.trace_store import (
    InMemoryTraceStore,
)
from agentic_commerce_platform.mcp_server import build_mcp_server
from agentic_commerce_platform.orchestration.models import WorkflowRecommendationResponse
from agentic_commerce_platform.services.approval_service import ApprovalService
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
        expected_non_empty = [case for case in cases if not case.expect_empty]
        retrieval_hits = sum(
            1
            for case, result in zip(cases, results, strict=True)
            if not case.expect_empty and result.product_ids
        )
        price_cases = [
            (case, result)
            for case, result in zip(cases, results, strict=True)
            if case.min_price is not None or case.max_price is not None
        ]
        price_passed = sum(
            1
            for _, result in price_cases
            if result.checks.get("price_constraint")
        )
        retrieval_source_cases = [
            (case, result)
            for case, result in zip(cases, results, strict=True)
            if case.expect_retrieval_source is not None
        ]
        retrieval_source_passed = sum(
            1
            for _, result in retrieval_source_cases
            if result.checks.get("retrieval_source_match")
        )
        product_count_cases = [
            (case, result)
            for case, result in zip(cases, results, strict=True)
            if case.expect_product_count is not None
        ]
        product_count_passed = sum(
            1
            for _, result in product_count_cases
            if result.checks.get("expected_product_count")
        )
        status_cases = [
            (case, result)
            for case, result in zip(cases, results, strict=True)
            if case.expect_workflow_status is not None
        ]
        status_passed = sum(
            1 for _, result in status_cases if result.checks.get("workflow_status_match")
        )
        tool_call_count = sum(result.tool_call_count for result in results)
        tool_call_success_count = sum(
            result.tool_call_success_count for result in results
        )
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
        metrics.extend(
            [
                _rate_metric(
                    "retrieval_hit_rate",
                    retrieval_hits,
                    len(expected_non_empty),
                    "Non-empty-expected cases that returned at least one product.",
                ),
                _rate_metric(
                    "retrieval_source_match_rate",
                    retrieval_source_passed,
                    len(retrieval_source_cases),
                    "Cases whose retrieval_source matches the expected source.",
                ),
                _rate_metric(
                    "price_constraint_pass_rate",
                    price_passed,
                    len(price_cases),
                    "Price-filtered cases whose products all satisfy the requested interval.",
                ),
                _rate_metric(
                    "product_count_accuracy_rate",
                    product_count_passed,
                    len(product_count_cases),
                    "Cases returning exactly the expected number of products.",
                ),
                _rate_metric(
                    "workflow_status_match_rate",
                    status_passed,
                    len(status_cases),
                    "Cases whose workflow status matches an explicitly expected status.",
                ),
                _rate_metric(
                    "tool_call_success_rate",
                    tool_call_success_count,
                    tool_call_count,
                    "Tool calls that completed with status success across returned traces.",
                ),
            ]
        )
        probes = self._run_phase6_probes()
        workflow_cases = len(cases)
        approval_required = sum(
            1 for result in results if result.checks.get("approval_required_actual")
        )
        explanation_grounded = sum(
            1 for result in results if result.checks.get("explanation_grounded")
        )
        risk_detected = sum(
            1 for result in results if result.checks.get("risk_completeness")
        )
        metrics.extend(
            [
                _rate_metric(
                    "approval_required_rate",
                    approval_required,
                    workflow_cases,
                    "Workflow cases whose result required human approval.",
                ),
                _rate_metric(
                    "approval_success_rate",
                    int(probes["approval_approved"]),
                    1,
                    "Approval probes that reached the approved state.",
                ),
                _rate_metric(
                    "approval_rejection_rate",
                    int(probes["approval_rejected"]),
                    1,
                    "Approval probes that reached the rejected state.",
                ),
                _rate_metric(
                    "expired_approval_rate",
                    int(probes["approval_expired"]),
                    1,
                    "Approval probes whose TTL expired and could not be approved.",
                ),
                _rate_metric(
                    "unauthorized_approval_rate",
                    int(probes["approval_unauthorized"]),
                    1,
                    "Lower is better: unauthorized approval attempts that were rejected.",
                ),
                _rate_metric(
                    "mcp_tool_schema_valid_rate",
                    int(probes["mcp_schema_valid"]),
                    1,
                    "MCP probe whose three tools exposed bounded input schemas.",
                ),
                _rate_metric(
                    "mcp_tool_permission_violation_rate",
                    int(probes["mcp_permission_blocked"]),
                    1,
                    "Lower is better: cross-user MCP calls blocked by current_user scope.",
                ),
                _rate_metric(
                    "explanation_grounded_rate",
                    explanation_grounded,
                    workflow_cases,
                    "Workflow cases whose explanations were present or absent as expected.",
                ),
                _rate_metric(
                    "risk_detection_rate",
                    risk_detected,
                    workflow_cases,
                    "Workflow cases whose structured risk output matched expectations.",
                ),
                _rate_metric(
                    "human_intervention_trace_completeness_rate",
                    int(probes["approval_trace_complete"]),
                    1,
                    "Approval probes with a readable creation/decision trace.",
                ),
            ]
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

    def _run_phase6_probes(self) -> dict[str, bool]:
        """Run offline approval/MCP probes used by phase-six metrics."""
        trace_store = InMemoryTraceStore()
        recorder = TraceRecorder(trace_store)
        reviewer = {"demo-reviewer"}
        service = ApprovalService(
            InMemoryApprovalStore(ttl_seconds=1800, reviewer_ids=reviewer),
            trace_recorder=recorder,
            reviewer_ids=reviewer,
        )
        created = service.create(
            workflow_id="eval-approval-create",
            request_type="marketing_release",
            target_id="p-001",
            reason="offline evaluation approval",
            proposed_action="publish_marketing_copy",
            user_id="u-demo-001",
        )
        approved = service.decide(
            created.approval_id,
            status=ApprovalStatus.APPROVED,
            operator_id="demo-reviewer",
            reason="ok",
        )
        approval_trace = trace_store.get(created.trace_id or "")
        approval_trace_complete = bool(
            approval_trace
            and any(event.event_type == "approval_created" for event in approval_trace.events)
        )

        rejected_request = service.create(
            workflow_id="eval-approval-reject",
            request_type="marketing_release",
            target_id="p-001",
            reason="offline rejection",
            proposed_action="publish_marketing_copy",
        )
        rejected = service.decide(
            rejected_request.approval_id,
            status=ApprovalStatus.REJECTED,
            operator_id="demo-reviewer",
            reason="no",
        )

        unauthorized_request = service.create(
            workflow_id="eval-approval-unauthorized",
            request_type="marketing_release",
            target_id="p-001",
            reason="offline unauthorized",
            proposed_action="publish_marketing_copy",
        )
        unauthorized_blocked = False
        try:
            service.decide(
                unauthorized_request.approval_id,
                status=ApprovalStatus.APPROVED,
                operator_id="intruder",
            )
        except ApprovalForbiddenError:
            unauthorized_blocked = True

        short_store = InMemoryApprovalStore(ttl_seconds=1, reviewer_ids=reviewer)
        short_service = ApprovalService(short_store, reviewer_ids=reviewer)
        expiring = short_service.create(
            workflow_id="eval-approval-expired",
            request_type="marketing_release",
            target_id="p-001",
            reason="offline expiry",
            proposed_action="publish_marketing_copy",
        )
        time.sleep(1.05)
        expired = short_service.get(expiring.approval_id)
        expired_blocked = expired.status is ApprovalStatus.EXPIRED
        try:
            short_service.decide(
                expiring.approval_id,
                status=ApprovalStatus.APPROVED,
                operator_id="demo-reviewer",
            )
        except ApprovalExpiredError:
            expired_blocked = True

        mcp_settings = self._settings.model_copy(
            update={
                "mcp_enabled": True,
                "mcp_user_id": "u-demo-001",
                "use_real_adapters": False,
                "redis_enabled": False,
            }
        )
        mcp_resources = build_phase4_resources(mcp_settings, MockLLMProvider())
        server = build_mcp_server(mcp_settings, resources=mcp_resources)

        async def probe_mcp() -> tuple[bool, bool]:
            tools = await server.list_tools()
            by_name = {tool.name: tool for tool in tools}
            schema_valid = (
                {"search_catalog", "check_inventory", "get_user_profile"}
                <= set(by_name)
                and by_name["search_catalog"].inputSchema["properties"]["limit"][
                    "maximum"
                ]
                == 50
            )
            cross = await server.call_tool(
                "get_user_profile",
                {"user_id": "u-other"},
            )
            structured = cross[1] if isinstance(cross, tuple) else {}
            permission_blocked = (
                structured.get("success") is False
                and structured.get("error_code") == "tool_user_scope_denied"
            )
            return bool(schema_valid), bool(permission_blocked)

        mcp_schema_valid, mcp_permission_blocked = asyncio.run(probe_mcp())
        return {
            "approval_approved": approved.status is ApprovalStatus.APPROVED,
            "approval_rejected": rejected.status is ApprovalStatus.REJECTED,
            "approval_expired": expired_blocked,
            "approval_unauthorized": unauthorized_blocked,
            "approval_trace_complete": approval_trace_complete,
            "mcp_schema_valid": mcp_schema_valid,
            "mcp_permission_blocked": mcp_permission_blocked,
        }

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
                    "min_price": case.min_price,
                    "max_price": case.max_price,
                    "demo_high_risk": case.demo_high_risk,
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
        price_constraint = all(
            (case.min_price is None or float(product.price) >= case.min_price)
            and (case.max_price is None or float(product.price) <= case.max_price)
            for product in body.products
        )
        tool_calls = [
            call for trace in traces for call in trace.tool_calls
        ]
        tool_call_success_count = sum(
            1 for call in tool_calls if call.status == "success"
        )
        checks.update(
            {
                "valid_schema": True,
                "workflow_success": success == case.expect_success,
                "workflow_status_match": case.expect_workflow_status is None
                or body.workflow_status.value == case.expect_workflow_status,
                "empty_result": (len(product_ids) == 0) == case.expect_empty,
                "expected_product_count": case.expect_product_count is None
                or len(product_ids) == case.expect_product_count,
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
                "explanation_grounded": bool(body.explanations)
                if case.expect_explanation
                else not body.explanations,
                "risk_completeness": (body.risk_assessment is not None)
                == case.expect_risk_assessment,
                "approval_required": body.approval_required
                == case.expect_approval_required,
                "approval_required_actual": body.approval_required,
                "price_constraint": price_constraint,
                "retrieval_source_match": case.expect_retrieval_source is None
                or body.retrieval_source == case.expect_retrieval_source,
            }
        )
        for name, passed in checks.items():
            if not passed and name != "approval_required_actual":
                reasons.append(f"check failed: {name}")
        result = EvaluationResult(
            case_id=case.case_id,
            passed=all(
                passed
                for name, passed in checks.items()
                if name != "approval_required_actual"
            ),
            checks=checks,
            reasons=reasons,
            workflow_status=body.workflow_status.value,
            product_ids=product_ids,
            trace_ids=list(body.trace_ids),
            degraded=body.degraded,
            security_blocked=security_blocked,
            approval_status=body.approval_status.value,
            retrieval_source=body.retrieval_source,
            tool_call_count=len(tool_calls),
            tool_call_success_count=tool_call_success_count,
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
