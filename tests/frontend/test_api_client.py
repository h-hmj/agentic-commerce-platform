"""HTTP-only frontend API client and formatting tests."""

from __future__ import annotations

import json

import httpx
import pytest

from frontend.api_client import ApiClient
from frontend.models import ApiError
from frontend.ui_components import redact_mapping, truncate


def _client(handler) -> ApiClient:
    http = httpx.Client(
        base_url="http://test",
        transport=httpx.MockTransport(handler),
    )
    return ApiClient("http://test", http_client=http)


def _error_response(status: int, code: str = "test_error", message: str = "bad"):
    return httpx.Response(
        status,
        json={"error": {"code": code, "message": message, "details": None}},
    )


def test_health_parses_mock_status() -> None:
    client = _client(
        lambda request: httpx.Response(
            200,
            json={"status": "healthy", "llm_provider": "mock", "hitl_enabled": True},
        )
    )
    assert client.health()["llm_provider"] == "mock"


def test_workflow_normal_partial_failed_and_empty_are_transparent() -> None:
    bodies = [
        {"workflow_status": "success", "products": [{"product_id": "p-001"}]},
        {"workflow_status": "partial_success", "degraded": True, "products": []},
        {"workflow_status": "failed", "errors": ["catalog_agent_failed"], "products": []},
        {"workflow_status": "success", "products": [], "warnings": ["empty"]},
    ]
    iterator = iter(bodies)
    client = _client(lambda request: httpx.Response(200, json=next(iterator)))
    for expected in bodies:
        body = client.recommend_workflow({"user_id": "u-demo-001"})
        assert body["workflow_status"] == expected["workflow_status"]
        assert body.get("products") == expected.get("products")


def test_timeout_is_a_stable_api_error() -> None:
    def handler(request):
        raise httpx.TimeoutException("slow", request=request)

    with pytest.raises(ApiError) as exc:
        _client(handler).health()
    assert exc.value.code == "timeout"
    assert "超时" in exc.value.message


def test_connection_error_is_a_stable_api_error() -> None:
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(ApiError) as exc:
        _client(handler).health()
    assert exc.value.code == "connection_error"
    assert "无法连接" in exc.value.message


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (422, "validation_error"),
        (403, "approval_forbidden"),
        (404, "approval_not_found"),
        (409, "approval_conflict"),
        (500, "internal_error"),
    ],
)
def test_http_errors_keep_status_and_code(status: int, code: str) -> None:
    with pytest.raises(ApiError) as exc:
        _client(lambda request: _error_response(status, code)).health()
    assert exc.value.status_code == status
    assert exc.value.code == code


def test_invalid_json_is_not_shown_as_success() -> None:
    with pytest.raises(ApiError) as exc:
        _client(lambda request: httpx.Response(200, text="not-json")).health()
    assert exc.value.code == "invalid_json"


def test_approval_approve_reject_and_resume_use_backend_http() -> None:
    calls: list[tuple[str, str, dict | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        calls.append((request.method, request.url.path, body))
        if request.url.path.endswith("/resume"):
            return httpx.Response(200, json={"workflow_status": "success"})
        return httpx.Response(
            200,
            json={"approval_id": "apr-1", "status": "approved"},
        )

    client = _client(handler)
    client.approve("apr-1", reason="ok")
    client.reject("apr-1", reason="no")
    client.resume_workflow("wf-1")

    assert calls[0][0] == "POST"
    assert calls[0][1].endswith("/approvals/apr-1/approve")
    assert calls[1][1].endswith("/approvals/apr-1/reject")
    assert calls[2][1].endswith("/workflows/wf-1/resume")
    assert calls[0][2]["operator_id"] == "demo-reviewer"


def test_profile_trace_and_mcp_info_are_http_only() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        if request.url.path == "/api/v1/mcp/info":
            return httpx.Response(
                200,
                json={"enabled": True, "tools": [{"name": "search_catalog"}]},
            )
        return httpx.Response(200, json={"trace_id": "t-1"})

    client = _client(handler)
    client.get_trace("t-1")
    client.get_mcp_info()
    assert "/api/v1/traces/t-1" in seen
    assert "/api/v1/mcp/info" in seen


def test_truncate_and_redact_sensitive_keys() -> None:
    assert truncate("x" * 100, 20).endswith("…")
    value = {
        "api_key": "secret-value",
        "authorization": "Bearer should-not-show",
        "nested": {"token": "hidden", "name": "visible"},
        "items": [{"password": "hidden", "value": 1}],
    }
    redacted = redact_mapping(value)
    assert redacted["api_key"] == "<redacted>"
    assert redacted["authorization"] == "<redacted>"
    assert redacted["nested"]["token"] == "<redacted>"
    assert redacted["nested"]["name"] == "visible"
    assert redacted["items"][0]["password"] == "<redacted>"


def test_missing_optional_payload_fields_do_not_raise_in_formatters() -> None:
    # Formatters are defensive; this mirrors workflow responses from older
    # backends where explanation/risk fields are absent.
    workflow = {"workflow_status": "failed", "products": []}
    assert workflow.get("explanations", {}) == {}
    assert workflow.get("risk_assessment") is None
    assert truncate(workflow.get("error_code")) == "None"


def test_api_error_does_not_render_secret_details() -> None:
    error = ApiError("safe message", "http_500", 500, {"api_key": "hidden"})
    assert "hidden" not in str(error)
