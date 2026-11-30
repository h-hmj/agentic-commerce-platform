"""Phase 4.5 trace API and backward-compatible workflow integration."""

from __future__ import annotations

import json


def test_workflow_returns_trace_ids_and_trace_api(client) -> None:
    """The workflow exposes trace IDs and the catalog trace contains its tool call."""
    response = client.post(
        "/api/v1/workflow/recommend",
        json={
            "user_id": "u-demo-001",
            "scene": "home",
            "num_items": 2,
            "context": {"keywords": ["python"], "category": "books"},
        },
    )
    assert response.status_code == 200
    body = response.json()
    assert body["workflow_status"] == "success"
    assert body["trace_ids"]
    assert len(body["trace_ids"]) == 5

    traces = []
    for trace_id in body["trace_ids"]:
        trace_response = client.get(f"/api/v1/traces/{trace_id}")
        assert trace_response.status_code == 200
        trace = trace_response.json()
        traces.append(trace)
        assert trace["agent_name"]
        assert trace["status"] == "success"
        assert "api_key" not in json.dumps(trace).lower()

    catalog_trace = next(
        trace for trace in traces if trace["agent_name"] == "catalog_agent"
    )
    assert catalog_trace["tool_calls"]
    assert catalog_trace["tool_calls"][0]["tool_name"] == "search_catalog"
    assert catalog_trace["used_mock_llm"] is True
    assert catalog_trace["used_real_llm"] is False

    missing = client.get("/api/v1/traces/does-not-exist")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"
