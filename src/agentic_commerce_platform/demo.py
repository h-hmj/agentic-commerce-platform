"""Offline phase-seven demonstration for interviews and local review.

This module exercises the real FastAPI app, the real LangGraph workflow, the
real MCP FastMCP server, and the in-memory approval store. It uses only demo
data, MockLLMProvider, and in-memory adapters. It does not write real user data
or call an external network.
"""

from __future__ import annotations

import asyncio
import json
import logging
import sys
from typing import Any

from fastapi.testclient import TestClient

from agentic_commerce_platform.agents.marketing_agent import MarketingAgent
from agentic_commerce_platform.agents.recommendation_agent import RecommendationAgent
from agentic_commerce_platform.agents.inventory_agent import InventoryAgent
from agentic_commerce_platform.api.app import create_app
from agentic_commerce_platform.api.composition import build_phase4_resources
from agentic_commerce_platform.domain.agent_models import (
    MarketingCopy,
    MarketingInput,
    MarketingOutput,
)
from agentic_commerce_platform.domain.enums import (
    MarketingProvider,
    MarketingStyle,
)
from agentic_commerce_platform.domain.models import AgentResult
from agentic_commerce_platform.infrastructure.llm import MockLLMProvider
from agentic_commerce_platform.mcp_server import build_mcp_server
from agentic_commerce_platform.orchestration.supervisor import (
    SupervisorOrchestrator,
    WorkflowRepositories,
)
from agentic_commerce_platform.services.workflow_service import WorkflowService
from agentic_commerce_platform.settings import Settings

__all__ = ["main", "run_demo"]


def _print(title: str, value: Any = None) -> None:
    print(f"\n=== {title} ===")
    if value is not None:
        if isinstance(value, str):
            print(value)
        else:
            print(json.dumps(value, ensure_ascii=False, indent=2))


class _DemoHighRiskMarketingAgent(MarketingAgent):
    """Deterministic non-compliant copy used only to demonstrate HITL."""

    async def execute(self, **kwargs: Any) -> AgentResult:
        request = kwargs.get("request")
        if not isinstance(request, MarketingInput):
            raise ValueError("Demo marketing agent requires MarketingInput")
        style = MarketingStyle.VALUE
        copies = [
            MarketingCopy(
                product_id=product.product_id,
                copy_text=f"绝对最好的商品：{product.name}，100% 值得买",
                style=style,
                compliance_passed=False,
                warnings=["prohibited_term"],
                provider=MarketingProvider.RULE_BASED,
            )
            for product in request.products
        ]
        output = MarketingOutput(copies=copies, style=style)
        return AgentResult(
            agent_name=self.name,
            success=True,
            data=output.model_dump(mode="json"),
        )


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        log_level="ERROR",
        llm_provider="mock",
        use_real_adapters=False,
        redis_enabled=False,
        security_check_enabled=True,
        prompt_risk_mode="block",
        hitl_enabled=True,
        approval_ttl_seconds=1800,
        mcp_enabled=True,
        mcp_user_id="u-demo-001",
    )


def _build_demo_high_risk_supervisor(app: Any, settings: Settings):
    resources = app.state.phase4_resources
    llm = MockLLMProvider()
    recommendation = RecommendationAgent(
        llm,
        trace_recorder=resources.trace_recorder,
    )
    inventory = InventoryAgent(
        resources.inventory_repository,
        llm,
        trace_recorder=resources.trace_recorder,
    )
    supervisor = SupervisorOrchestrator(
        profile_agent=resources.profile_service.agent,
        catalog_agent=resources.catalog_service.agent,
        recommendation_agent=recommendation,
        inventory_agent=inventory,
        marketing_agent=_DemoHighRiskMarketingAgent(llm),
        repositories=WorkflowRepositories(
            user_behavior=resources.behavior_repository,
            catalog=resources.catalog_repository,
            inventory=resources.inventory_repository,
        ),
        llm_provider=llm,
        settings=settings,
        approval_service=resources.approval_service,
        trace_recorder=resources.trace_recorder,
    )
    return WorkflowService(supervisor)


def _structured(result: tuple[Any, ...]) -> dict[str, Any]:
    if len(result) >= 2 and isinstance(result[1], dict):
        return result[1]
    return {}


async def _mcp_demo(settings: Settings) -> None:
    resources = build_phase4_resources(settings, MockLLMProvider())
    server = build_mcp_server(settings, resources=resources)
    tools = await server.list_tools()
    _print(
        "MCP tools",
        [
            {
                "name": tool.name,
                "required": tool.inputSchema.get("required", []),
                "properties": sorted(tool.inputSchema.get("properties", {})),
            }
            for tool in tools
        ],
    )
    search = _structured(
        await server.call_tool("search_catalog", {"query": "python", "limit": 2})
    )
    _print(
        "MCP search_catalog",
        {
            "success": search.get("success"),
            "product_ids": [
                product["product_id"]
                for product in search.get("data", {}).get("products", [])
            ],
            "trace_id": search.get("trace_id"),
            "data_source": search.get("data_source"),
        },
    )
    cross = _structured(
        await server.call_tool("get_user_profile", {"user_id": "u-other"})
    )
    _print(
        "MCP current_user denial",
        {
            "success": cross.get("success"),
            "error_code": cross.get("error_code"),
        },
    )


def run_demo() -> None:
    """Run the complete offline demonstration; raise on any failed step."""
    # LangGraph warns about its internal Pydantic msgpack registry on every
    # checkpoint resume. It is a library-level warning, not a demo failure.
    logging.getLogger("langgraph.checkpoint.serde.jsonplus").setLevel(logging.ERROR)
    settings = _settings()
    app = create_app(settings)
    with TestClient(app) as client:
        health = client.get("/health")
        health.raise_for_status()
        _print("health", health.json())

        skeleton = client.post(
            "/api/v1/recommend",
            json={"user_id": "u-demo-001", "scene": "home", "num_items": 2},
        )
        skeleton.raise_for_status()
        _print(
            "phase-one skeleton",
            {"status": skeleton.json()["status"], "products": skeleton.json()["products"]},
        )

        workflow = client.post(
            "/api/v1/workflow/recommend",
            json={
                "user_id": "u-demo-001",
                "scene": "home",
                "num_items": 2,
                "context": {"keywords": ["python"]},
            },
        )
        workflow.raise_for_status()
        body = workflow.json()
        _print(
            "LangGraph five-agent workflow",
            {
                "workflow_status": body["workflow_status"],
                "agent_names": sorted(body["agent_results"]),
                "products": [p["product_id"] for p in body["products"]],
                "explanations": body["explanations"],
                "risk_assessment": body["risk_assessment"],
            },
        )

        catalog = client.post(
            "/api/v1/catalog/search",
            json={"query": "python", "limit": 2},
        )
        catalog.raise_for_status()
        _print(
            "catalog search",
            {
                "products": [p["product_id"] for p in catalog.json()["products"]],
                "source": catalog.json()["source"],
                "degraded": catalog.json()["degraded"],
            },
        )

        retrieval = client.post(
            "/api/v1/retrieval/search",
            json={"query": "python", "top_k": 3},
        )
        retrieval.raise_for_status()
        _print(
            "RAG retrieval",
            {
                "candidates": [
                    {
                        "product_id": item["product"]["product_id"],
                        "score": item["score"],
                    }
                    for item in retrieval.json()["candidates"]
                ],
                "source": retrieval.json()["retrieval_source"],
            },
        )

        profile = client.get("/api/v1/users/u-demo-001/profile")
        profile.raise_for_status()
        _print(
            "user profile",
            {
                "user_id": profile.json()["user_id"],
                "segments": profile.json()["segments"],
                "preferred_categories": profile.json()["preferred_categories"],
                "memory_source": profile.json()["memory_source"],
            },
        )

        behavior = client.post(
            "/api/v1/users/u-phase7-demo/behaviors",
            json={
                "behavior_type": "view",
                "item_id": "p-001",
                "category": "books",
                "metadata": {"demo": True},
            },
        )
        behavior.raise_for_status()
        _print(
            "memory behavior write",
            {"behavior_type": behavior.json()["behavior_type"], "demo": True},
        )

        catalog_agent_result = body["agent_results"]["catalog_agent"]
        trace = client.get(f"/api/v1/traces/{catalog_agent_result['trace_id']}")
        trace.raise_for_status()
        trace_body = trace.json()
        _print(
            "Tool Calling trace",
            {
                "trace_id": trace_body["trace_id"],
                "agent_name": trace_body["agent_name"],
                "tool_calls": [
                    {
                        "tool_name": call["tool_name"],
                        "status": call["status"],
                        "attempts": call["attempts"],
                    }
                    for call in trace_body["tool_calls"]
                ],
            },
        )

        # Replace only the demo app's workflow service with a deterministic
        # non-compliant marketing agent; production modules are unchanged.
        app.state.workflow_service = _build_demo_high_risk_supervisor(app, settings)
        high_risk = client.post(
            "/api/v1/workflow/recommend",
            json={
                "user_id": "u-demo-001",
                "scene": "home",
                "num_items": 2,
                "context": {"keywords": ["python"]},
            },
        )
        high_risk.raise_for_status()
        pending = high_risk.json()
        if pending["workflow_status"] != "pending_approval":
            raise RuntimeError("demo high-risk workflow did not pause for approval")
        _print(
            "HITL pending",
            {
                "workflow_id": pending["request_id"],
                "workflow_status": pending["workflow_status"],
                "approval_id": pending["approval_id"],
                "approval_status": pending["approval_status"],
                "http_blocked": False,
            },
        )

        approve = client.post(
            f"/api/v1/approvals/{pending['approval_id']}/approve",
            json={"operator_id": "demo-reviewer", "reason": "demo approval"},
        )
        approve.raise_for_status()
        _print("approval approve", {"status": approve.json()["status"]})

        resumed = client.post(
            f"/api/v1/workflows/{pending['request_id']}/resume"
        )
        resumed.raise_for_status()
        _print(
            "LangGraph resume",
            {
                "workflow_status": resumed.json()["workflow_status"],
                "approval_status": resumed.json()["approval_status"],
                "products": [p["product_id"] for p in resumed.json()["products"]],
            },
        )

        rejected = client.post(
            "/api/v1/workflow/recommend",
            json={
                "user_id": "u-demo-001",
                "scene": "home",
                "num_items": 2,
                "context": {"keywords": ["python"]},
            },
        )
        rejected.raise_for_status()
        rejected_body = rejected.json()
        reject = client.post(
            f"/api/v1/approvals/{rejected_body['approval_id']}/reject",
            json={"operator_id": "demo-reviewer", "reason": "demo rejection"},
        )
        reject.raise_for_status()
        rejected_resume = client.post(
            f"/api/v1/workflows/{rejected_body['request_id']}/resume"
        )
        rejected_resume.raise_for_status()
        _print(
            "HITL rejection path",
            {
                "approval_status": rejected_resume.json()["approval_status"],
                "workflow_status": rejected_resume.json()["workflow_status"],
                "products_preserved": len(rejected_resume.json()["products"]),
            },
        )

    asyncio.run(_mcp_demo(settings))
    print("\n=== demo complete: offline, demo data, MockLLMProvider ===")


def main() -> None:
    """Run the demo and return a non-zero exit code on failure."""
    try:
        run_demo()
    except Exception as exc:
        print(f"DEMO FAILED: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise


if __name__ == "__main__":
    main()
