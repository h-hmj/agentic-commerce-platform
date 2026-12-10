"""HTTP-only client used by the Streamlit demo."""

from __future__ import annotations

from typing import Any
from urllib.parse import urljoin

import httpx

from frontend.models import ApiError

__all__ = ["ApiClient", "DEFAULT_BASE_URL"]


DEFAULT_BASE_URL = "http://127.0.0.1:8012"

_FRIENDLY = {
    422: "请求参数校验失败，请检查输入。",
    403: "当前操作未获授权。",
    404: "请求的资源不存在。",
    409: "资源状态冲突或审批已过期。",
    500: "后端服务内部错误，请稍后重试。",
    502: "后端网关或服务不可用。",
    503: "后端依赖暂时不可用。",
}


class ApiClient:
    """Synchronous HTTP client with stable error and timeout behavior."""

    def __init__(
        self,
        base_url: str = DEFAULT_BASE_URL,
        *,
        timeout: float = 30.0,
        http_client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self._owns_client = http_client is None
        self._client = http_client or httpx.Client(
            base_url=self.base_url,
            timeout=timeout,
            # Local demo API must not be routed through a desktop HTTP_PROXY.
            trust_env=False,
        )

    def close(self) -> None:
        if self._owns_client:
            self._client.close()

    def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        url = urljoin(f"{self.base_url}/", path.lstrip("/"))
        try:
            response = self._client.request(method, url, **kwargs)
        except httpx.TimeoutException as exc:
            raise ApiError("请求后端超时，请稍后重试。", "timeout") from exc
        except httpx.ConnectError as exc:
            raise ApiError(
                "无法连接后端 API，请确认服务已启动且 Base URL 正确。",
                "connection_error",
            ) from exc
        except httpx.HTTPError as exc:
            raise ApiError("后端请求失败。", "http_error") from exc

        if response.status_code >= 400:
            code, message = self._parse_error(response)
            raise ApiError(
                message or _FRIENDLY.get(response.status_code, "后端返回错误。"),
                code,
                response.status_code,
            )
        try:
            body = response.json()
        except ValueError as exc:
            raise ApiError("后端返回了非 JSON 响应。", "invalid_json") from exc
        if not isinstance(body, dict):
            raise ApiError("后端响应格式异常。", "invalid_response")
        return body

    @staticmethod
    def _parse_error(response: httpx.Response) -> tuple[str, str]:
        try:
            body = response.json()
        except ValueError:
            return f"http_{response.status_code}", _FRIENDLY.get(
                response.status_code,
                "后端返回错误。",
            )
        if isinstance(body, dict) and isinstance(body.get("error"), dict):
            error = body["error"]
            code = str(error.get("code") or f"http_{response.status_code}")
            message = str(error.get("message") or _FRIENDLY.get(response.status_code, ""))
            return code, message or "后端返回错误。"
        detail = body.get("detail") if isinstance(body, dict) else None
        return f"http_{response.status_code}", str(detail or _FRIENDLY.get(response.status_code, "后端返回错误。"))

    def health(self) -> dict[str, Any]:
        return self._request("GET", "/health")

    def recommend_workflow(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/api/v1/workflow/recommend", json=payload)

    def get_profile(self, user_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/users/{user_id}/profile")

    def record_behavior(self, user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/users/{user_id}/behaviors",
            json=payload,
        )

    def get_trace(self, trace_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/traces/{trace_id}")

    def get_approval(self, approval_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/approvals/{approval_id}")

    def approve(
        self,
        approval_id: str,
        *,
        operator_id: str = "demo-reviewer",
        reason: str = "",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/approvals/{approval_id}/approve",
            json={"operator_id": operator_id, "reason": reason},
        )

    def reject(
        self,
        approval_id: str,
        *,
        operator_id: str = "demo-reviewer",
        reason: str = "",
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            f"/api/v1/approvals/{approval_id}/reject",
            json={"operator_id": operator_id, "reason": reason},
        )

    def get_workflow(self, workflow_id: str) -> dict[str, Any]:
        return self._request("GET", f"/api/v1/workflows/{workflow_id}")

    def resume_workflow(self, workflow_id: str) -> dict[str, Any]:
        return self._request("POST", f"/api/v1/workflows/{workflow_id}/resume")

    def get_mcp_info(self) -> dict[str, Any]:
        return self._request("GET", "/api/v1/mcp/info")
