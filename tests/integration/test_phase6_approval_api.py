"""Phase-six approval API and workflow resume integration tests."""

from __future__ import annotations

from fastapi.testclient import TestClient

from agentic_commerce_platform.api.app import create_app
from agentic_commerce_platform.domain.agent_models import MarketingCopy, MarketingOutput
from agentic_commerce_platform.domain.enums import MarketingProvider, MarketingStyle
from agentic_commerce_platform.services.workflow_service import WorkflowService
from agentic_commerce_platform.settings import Settings
from tests.workflow_helpers import (
    FixedResultAgent,
    agent_result,
    make_supervisor,
)


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        log_level="ERROR",
        llm_provider="mock",
        use_real_adapters=False,
        redis_enabled=False,
        hitl_enabled=True,
        approval_ttl_seconds=1800,
    )


def _poor_marketing_agent() -> FixedResultAgent:
    copy = MarketingCopy(
        product_id="p-001",
        copy="绝对最好的商品",
        style=MarketingStyle.VALUE,
        compliance_passed=False,
        warnings=["prohibited_term"],
        provider=MarketingProvider.RULE_BASED,
    )
    output = MarketingOutput(copies=[copy], style=MarketingStyle.VALUE)
    return FixedResultAgent(
        "marketing_agent",
        agent_result(
            "marketing_agent",
            success=True,
            data=output.model_dump(mode="json"),
        ),
    )


def test_approval_api_state_machine_and_trace() -> None:
    """Create/approve/duplicate/unauthorized/missing paths are stable."""
    app = create_app(_settings())
    with TestClient(app) as client:
        created = client.post(
            "/api/v1/approvals",
            json={
                "workflow_id": "approval-api-1",
                "reason": "high risk marketing copy",
                "target_id": "p-001",
                "user_id": "u-demo-001",
            },
        )
        assert created.status_code == 201
        approval = created.json()
        approval_id = approval["approval_id"]
        assert approval["status"] == "pending"
        assert approval["trace_id"]

        fetched = client.get(f"/api/v1/approvals/{approval_id}")
        assert fetched.status_code == 200
        trace = client.get(f"/api/v1/traces/{approval['trace_id']}")
        assert trace.status_code == 200
        assert any(
            event["event_type"] == "approval_created"
            for event in trace.json()["events"]
        )

        forbidden = client.post(
            f"/api/v1/approvals/{approval_id}/approve",
            json={"operator_id": "intruder", "reason": "not allowed"},
        )
        assert forbidden.status_code == 403
        assert forbidden.json()["error"]["code"] == "approval_forbidden"

        approved = client.post(
            f"/api/v1/approvals/{approval_id}/approve",
            json={"operator_id": "demo-reviewer", "reason": "reviewed"},
        )
        assert approved.status_code == 200
        assert approved.json()["status"] == "approved"
        assert approved.json()["decided_by"] == "demo-reviewer"

        duplicate = client.post(
            f"/api/v1/approvals/{approval_id}/approve",
            json={"operator_id": "demo-reviewer"},
        )
        assert duplicate.status_code == 409
        assert duplicate.json()["error"]["code"] == "approval_conflict"

        missing = client.get("/api/v1/approvals/apr-missing")
        assert missing.status_code == 404
        assert missing.json()["error"]["code"] == "approval_not_found"

        invalid = client.post(f"/api/v1/approvals/{approval_id}/reject", json={})
        assert invalid.status_code == 422


def test_reject_api_is_exactly_once() -> None:
    """Rejection is a distinct terminal state and cannot be approved after."""
    app = create_app(_settings())
    with TestClient(app) as client:
        approval = client.post(
            "/api/v1/approvals",
            json={"workflow_id": "approval-api-reject", "reason": "review"},
        ).json()
        rejected = client.post(
            f"/api/v1/approvals/{approval['approval_id']}/reject",
            json={"operator_id": "demo-reviewer", "reason": "prohibited"},
        )
        assert rejected.status_code == 200
        assert rejected.json()["status"] == "rejected"
        late_approve = client.post(
            f"/api/v1/approvals/{approval['approval_id']}/approve",
            json={"operator_id": "demo-reviewer"},
        )
        assert late_approve.status_code == 409


def test_workflow_api_pending_approval_and_resume() -> None:
    """The API exposes pending state and resumes the real graph checkpoint."""
    app = create_app(_settings())
    supervisor = make_supervisor(
        _settings(),
        agent_overrides={"marketing_agent": _poor_marketing_agent()},
        approval_service=app.state.approval_service,
        trace_recorder=app.state.phase4_resources.trace_recorder,
    )
    app.state.workflow_service = WorkflowService(supervisor)

    with TestClient(app) as client:
        pending = client.post(
            "/api/v1/workflow/recommend",
            json={
                "user_id": "u-demo-001",
                "scene": "home",
                "num_items": 2,
                "context": {"keywords": ["python"]},
            },
        )
        assert pending.status_code == 200
        body = pending.json()
        assert body["workflow_status"] == "pending_approval"
        assert body["status"] == "pending_approval"
        assert body["approval_required"] is True
        assert body["approval_id"]
        assert body["products"]
        assert body["risk_assessment"]["risk_codes"]

        workflow_id = body["request_id"]
        workflow_traces = [
            client.get(f"/api/v1/traces/{trace_id}").json()
            for trace_id in body["trace_ids"]
            if client.get(f"/api/v1/traces/{trace_id}").status_code == 200
        ]
        assert any(
            trace["agent_name"] == "workflow"
            and any(event["event_type"] == "workflow_paused" for event in trace["events"])
            for trace in workflow_traces
        )
        pending_get = client.get(f"/api/v1/workflows/{workflow_id}")
        assert pending_get.status_code == 200
        assert pending_get.json()["approval_status"] == "pending"

        conflict = client.post(f"/api/v1/workflows/{workflow_id}/resume")
        assert conflict.status_code == 409

        approved = client.post(
            f"/api/v1/approvals/{body['approval_id']}/approve",
            json={"operator_id": "demo-reviewer", "reason": "approved"},
        )
        assert approved.status_code == 200

        resumed = client.post(f"/api/v1/workflows/{workflow_id}/resume")
        assert resumed.status_code == 200
        resumed_body = resumed.json()
        assert resumed_body["approval_status"] == "approved"
        assert resumed_body["workflow_status"] == "partial_success"
        assert resumed_body["products"]

        assert client.get("/api/v1/workflows/unknown-workflow").status_code == 404
