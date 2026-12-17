"""Backend contracts used by the Streamlit frontend."""

from __future__ import annotations

import json
from unittest.mock import patch

from fastapi.testclient import TestClient

from agentic_commerce_platform.api.app import create_app
from agentic_commerce_platform.infrastructure.llm import MockLLMProvider
from agentic_commerce_platform.settings import Settings


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        log_level="ERROR",
        llm_provider="mock",
        use_real_adapters=False,
        redis_enabled=False,
        hitl_enabled=True,
        mcp_enabled=True,
        approval_ttl_seconds=1800,
    )


def test_cors_allows_configured_react_origins_only() -> None:
    """CORS is explicit and does not open arbitrary origins by default."""
    app = create_app(_settings())
    with TestClient(app) as client:
        allowed = client.options(
            "/api/v1/mcp/info",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert allowed.status_code == 200
        assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"

        denied = client.options(
            "/api/v1/mcp/info",
            headers={
                "Origin": "https://evil.example",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert denied.headers.get("access-control-allow-origin") is None


def test_workflow_catalog_respects_optional_price_range() -> None:
    """Frontend price inputs are enforced by the real catalog search path."""
    app = create_app(_settings())
    with TestClient(app) as client:
        response = client.post(
            "/api/v1/workflow/recommend",
            json={
                "user_id": "u-demo-001",
                "scene": "home",
                "num_items": 5,
                "context": {
                    "keywords": [],
                    "category": "books",
                    "min_price": 40,
                    "max_price": 100,
                },
            },
        )
        assert response.status_code == 200
        products = response.json()["products"]
        assert products
        assert all(40 <= float(product["price"]) <= 100 for product in products)


def test_multi_turn_conversation_keeps_query_and_price_context() -> None:
    """Follow-up messages reuse session context and rerun the real workflow."""
    app = create_app(_settings())
    with TestClient(app) as client:
        created = client.post(
            "/api/v1/conversations",
            json={
                "user_id": "u-demo-001",
                "num_items": 3,
                "min_price": 40,
                "max_price": 100,
            },
        )
        assert created.status_code == 201
        conversation_id = created.json()["conversation_id"]

        first = client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"message": "适合学习的 Python 书籍"},
        )
        assert first.status_code == 200
        assert first.json()["query"] == "适合学习的 Python 书籍"
        assert first.json()["context"]["max_price"] == 100.0
        assert first.json()["workflow"]["products"]

        cheaper = client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"message": "再便宜一点"},
        )
        assert cheaper.status_code == 200
        body = cheaper.json()
        assert body["query"] == "适合学习的 Python 书籍"
        assert body["context"]["max_price"] is not None
        assert all(
            float(product["price"]) <= body["context"]["max_price"]
            for product in body["workflow"]["products"]
        )

        history = client.get(f"/api/v1/conversations/{conversation_id}")
        assert history.status_code == 200
        roles = [message["role"] for message in history.json()["messages"]]
        assert roles == ["user", "assistant", "user", "assistant"]


def test_first_message_budget_uses_initial_query_and_filters() -> None:
    """A first-turn budget message must not become the product query."""
    app = create_app(_settings())
    with TestClient(app) as client:
        created = client.post(
            "/api/v1/conversations",
            json={
                "user_id": "u-demo-001",
                "query": "适合学习的 Python 书籍",
                "min_price": 40,
                "max_price": 300,
                "num_items": 3,
            },
        )
        assert created.status_code == 201
        conversation_id = created.json()["conversation_id"]
        turn = client.post(
            f"/api/v1/conversations/{conversation_id}/messages",
            json={"message": "预算 100"},
        )
        assert turn.status_code == 200
        body = turn.json()
        assert body["query"] == "适合学习的 Python 书籍"
        assert body["context"]["max_price"] == 100.0
        assert all(float(product["price"]) <= 100 for product in body["workflow"]["products"])


def test_conversation_uses_llm_intent_when_available() -> None:
    """A valid structured LLM intent is used instead of the rule parser."""
    response = json.dumps(
        {
            "intent": "max_price",
            "query": "适合学习的 Python 书籍",
            "min_price": None,
            "max_price": 100,
            "in_stock_only": False,
            "confidence": 0.95,
        },
        ensure_ascii=False,
    )
    with patch(
        "agentic_commerce_platform.api.app.build_llm_provider",
        return_value=MockLLMProvider(response=response),
    ):
        app = create_app(_settings())
        with TestClient(app) as client:
            created = client.post(
                "/api/v1/conversations",
                json={
                    "user_id": "u-demo-001",
                    "query": "适合学习的 Python 书籍",
                    "max_price": 300,
                    "num_items": 3,
                },
            )
            conversation_id = created.json()["conversation_id"]
            turn = client.post(
                f"/api/v1/conversations/{conversation_id}/messages",
                json={"message": "预算 100"},
            )
            assert turn.status_code == 200
            body = turn.json()
            assert body["intent"] == "max_price"
            assert body["intent_source"] == "llm"
            assert body["context"]["max_price"] == 100.0


def test_frontend_high_risk_flow_and_mcp_metadata() -> None:
    """The frontend's real workflow/HITL/MCP endpoints work end to end."""
    app = create_app(_settings())
    with TestClient(app) as client:
        mcp = client.get("/api/v1/mcp/info")
        assert mcp.status_code == 200
        info = mcp.json()
        assert info["enabled"] is True
        assert len(info["tools"]) == 3
        assert {tool["name"] for tool in info["tools"]} == {
            "search_catalog",
            "check_inventory",
            "get_user_profile",
        }
        assert all("api_key" not in tool for tool in info["tools"])

        pending = client.post(
            "/api/v1/workflow/recommend",
            json={
                "user_id": "u-demo-001",
                "scene": "home",
                "num_items": 2,
                "context": {
                    "keywords": ["python"],
                    "demo_high_risk": True,
                },
            },
        )
        assert pending.status_code == 200
        body = pending.json()
        assert body["workflow_status"] == "pending_approval"
        assert body["approval_required"] is True
        assert body["approval_id"]
        assert body["products"]

        approved = client.post(
            f"/api/v1/approvals/{body['approval_id']}/approve",
            json={"operator_id": "demo-reviewer", "reason": "frontend check"},
        )
        assert approved.status_code == 200
        resumed = client.post(
            f"/api/v1/workflows/{body['request_id']}/resume"
        )
        assert resumed.status_code == 200
        assert resumed.json()["approval_status"] == "approved"
        assert resumed.json()["products"]
