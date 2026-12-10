"""Streamlit demo frontend for the Agentic Commerce Platform.

Run with:
    streamlit run frontend/streamlit_app.py --server.port 8501

The frontend only talks to the FastAPI HTTP API. It does not import or invoke
backend Agents, repositories, databases, or tool executors directly.
"""

from __future__ import annotations

import os
from typing import Any

import streamlit as st

from frontend.api_client import DEFAULT_BASE_URL, ApiClient
from frontend.models import ApiError
from frontend.ui_components import (
    redact_mapping,
    render_explanations,
    render_health,
    render_mcp_info,
    render_profile,
    render_products,
    render_risk,
    render_trace,
    render_workflow,
)

__all__ = ["main"]

_API_BASE_DEFAULT = os.getenv("FRONTEND_API_BASE_URL", DEFAULT_BASE_URL)
_TIMEOUT_DEFAULT = float(os.getenv("FRONTEND_TIMEOUT_SECONDS", "30"))
_DEBUG_DEFAULT = os.getenv("FRONTEND_DEBUG", "false").lower() == "true"

_STATE_DEFAULTS: dict[str, Any] = {
    "workflow": None,
    "profile": None,
    "health": None,
    "mcp_info": None,
    "approval": None,
    "traces": [],
    "error": None,
    "action_message": None,
    "trace_errors": [],
    "debug": _DEBUG_DEFAULT,
}


def _init_state() -> None:
    for key, value in _STATE_DEFAULTS.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _client(base_url: str, timeout: float) -> ApiClient:
    return ApiClient(base_url=base_url, timeout=timeout)


def _refresh_traces(client: ApiClient, workflow: dict[str, Any]) -> None:
    traces = []
    errors = []
    for trace_id in workflow.get("trace_ids", []):
        try:
            traces.append(client.get_trace(trace_id))
        except ApiError as exc:
            errors.append(f"{trace_id}: {exc.code}")
    st.session_state["traces"] = traces
    st.session_state["trace_errors"] = errors


def _load_approval(client: ApiClient, workflow: dict[str, Any]) -> None:
    approval_id = workflow.get("approval_id")
    if not approval_id:
        st.session_state["approval"] = None
        return
    try:
        st.session_state["approval"] = client.get_approval(approval_id)
    except ApiError as exc:
        st.session_state["approval"] = None
        st.session_state["action_message"] = f"审批状态读取失败：{exc}"


def _run_recommendation(
    client: ApiClient,
    *,
    user_id: str,
    query: str,
    category: str | None,
    num_items: int,
    demo_high_risk: bool,
) -> None:
    try:
        health = client.health()
        profile = client.get_profile(user_id)
        mcp_info = client.get_mcp_info()
        payload = {
            "user_id": user_id,
            "scene": "home",
            "num_items": num_items,
            "context": {
                "keywords": [query] if query.strip() else [],
                "category": category or None,
                "demo_high_risk": demo_high_risk,
            },
        }
        workflow = client.recommend_workflow(payload)
        st.session_state.update(
            {
                "health": health,
                "profile": profile,
                "mcp_info": mcp_info,
                "workflow": workflow,
                "error": None,
                "action_message": None,
            }
        )
        _refresh_traces(client, workflow)
        _load_approval(client, workflow)
    except ApiError as exc:
        st.session_state.update(
            {
                "error": exc,
                "workflow": None,
                "profile": None,
                "approval": None,
                "traces": [],
            }
        )


def _resume_after_decision(
    client: ApiClient,
    *,
    workflow: dict[str, Any],
    decision: str,
    reason: str,
) -> None:
    workflow_id = workflow.get("request_id")
    approval_id = workflow.get("approval_id")
    if not workflow_id or not approval_id:
        st.session_state["action_message"] = "缺少 workflow_id 或 approval_id。"
        return
    try:
        if decision == "approve":
            client.approve(approval_id, reason=reason)
        else:
            client.reject(approval_id, reason=reason)
        resumed = client.resume_workflow(workflow_id)
        st.session_state["workflow"] = resumed
        st.session_state["action_message"] = (
            "审批批准并恢复工作流完成。" if decision == "approve" else "审批拒绝，工作流已安全结束。"
        )
        _refresh_traces(client, resumed)
        _load_approval(client, resumed)
    except ApiError as exc:
        st.session_state["action_message"] = f"审批/恢复失败：{exc}"


def _render_approval_panel(client: ApiClient) -> None:
    workflow = st.session_state.get("workflow") or {}
    approval = st.session_state.get("approval")
    if not workflow.get("approval_required") and not approval:
        return
    st.subheader("HITL 人工审批")
    if workflow.get("workflow_status") == "pending_approval":
        st.warning("当前工作流等待人工审批，HTTP 请求没有被阻塞。")
    if approval:
        st.write(
            {
                "approval_id": approval.get("approval_id"),
                "workflow_id": approval.get("workflow_id"),
                "status": approval.get("status"),
                "risk_level": approval.get("risk_level"),
                "request_type": approval.get("request_type"),
                "reason": approval.get("reason"),
                "proposed_action": approval.get("proposed_action"),
                "expires_at": approval.get("expires_at"),
                "decided_by": approval.get("decided_by"),
                "decision_reason": approval.get("decision_reason"),
            }
        )
    if approval and approval.get("status") == "pending":
        reason = st.text_input(
            "审批原因",
            value="已人工复核演示文案",
            key="approval_reason",
        )
        col_a, col_b, col_c = st.columns(3)
        if col_a.button("批准并恢复", type="primary"):
            _resume_after_decision(
                client,
                workflow=workflow,
                decision="approve",
                reason=reason,
            )
            st.rerun()
        if col_b.button("拒绝并结束"):
            _resume_after_decision(
                client,
                workflow=workflow,
                decision="reject",
                reason=reason,
            )
            st.rerun()
        if col_c.button("刷新审批状态"):
            _load_approval(client, workflow)
            if workflow.get("request_id"):
                try:
                    st.session_state["workflow"] = client.get_workflow(
                        workflow["request_id"]
                    )
                except ApiError as exc:
                    st.session_state["action_message"] = f"刷新失败：{exc}"
            st.rerun()
    st.caption("审批状态由后端 ApprovalStore 控制；前端不能直接修改状态或伪造批准。")


def _render_debug(error: Any) -> None:
    if not st.session_state.get("debug") or error is None:
        return
    with st.expander("调试信息（不含凭证）"):
        st.code(
            str(redact_mapping(error.details if isinstance(error, ApiError) else error)),
            language="json",
        )


def main() -> None:
    st.set_page_config(
        page_title="Agentic Commerce Platform",
        page_icon="🛍️",
        layout="wide",
    )
    _init_state()
    st.title("Agentic Commerce Platform")
    st.caption(
        "多 Agent 电商演示前端 · Mock LLM / 内存数据 · 通过 FastAPI HTTP API 调用后端"
    )

    with st.sidebar:
        st.header("演示配置")
        base_url = st.text_input("API Base URL", value=_API_BASE_DEFAULT)
        timeout = st.number_input(
            "请求超时（秒）",
            min_value=1.0,
            max_value=120.0,
            value=_TIMEOUT_DEFAULT,
            step=1.0,
        )
        user_id = st.text_input("user_id", value="u-demo-001")
        query = st.text_input("购物需求", value="适合学习的 Python 书籍")
        category = st.text_input("category（可选）", value="")
        col_price_a, col_price_b = st.columns(2)
        col_price_a.number_input("min_price", min_value=0.0, value=0.0, step=10.0)
        col_price_b.number_input("max_price", min_value=0.0, value=0.0, step=10.0)
        st.caption("当前 workflow API 不接收价格过滤；价格由后端规则和画像处理。")
        num_items = st.slider("num_items", min_value=1, max_value=10, value=3)
        demo_high_risk = st.checkbox(
            "HITL 演示：强制高风险营销文案",
            value=False,
            help="仅用于演示真实审批路径；不是真实广告发布。",
        )
        start = st.button("开始推荐", type="primary", use_container_width=True)
        clear = st.button("清空结果", use_container_width=True)
        st.caption("默认 Mock；无需真实 API Key。浏览器不保存敏感凭证。")

    if clear:
        for key, value in _STATE_DEFAULTS.items():
            st.session_state[key] = value
        st.rerun()

    if start:
        client = _client(base_url, timeout)
        try:
            with st.spinner("正在调用后端工作流..."):
                _run_recommendation(
                    client,
                    user_id=user_id,
                    query=query,
                    category=category or None,
                    num_items=num_items,
                    demo_high_risk=demo_high_risk,
                )
        finally:
            client.close()

    stale_client = _client(base_url, timeout)
    try:
        if st.session_state.get("error") is not None:
            error = st.session_state["error"]
            st.error(f"请求失败：{error}")
            _render_debug(error)
        elif st.session_state.get("action_message"):
            message = st.session_state["action_message"]
            if "失败" in message:
                st.error(message)
            else:
                st.info(message)

        health = st.session_state.get("health")
        if health:
            render_health(health)
        else:
            st.info("尚未加载后端健康状态。请启动 API 后点击“开始推荐”。")

        if st.session_state.get("profile"):
            render_profile(st.session_state["profile"])

        workflow = st.session_state.get("workflow")
        if workflow:
            render_workflow(workflow)
            render_products(
                workflow.get("products", []),
                workflow.get("explanations", {}),
            )
            render_explanations(workflow.get("explanations", {}))
            render_risk(workflow.get("risk_assessment"))
            _render_approval_panel(stale_client)
        else:
            st.info("输入购物需求后点击“开始推荐”。")

        if st.session_state.get("trace_errors"):
            st.warning(
                "部分 trace 读取失败：" + ", ".join(st.session_state["trace_errors"])
            )
        traces = st.session_state.get("traces", [])
        if traces:
            st.subheader("Trace 与 Tool Calling")
            st.caption("Trace 只存在后端进程内存；敏感字段由后端脱敏。")
            for trace in traces:
                render_trace(trace)

        mcp_info = st.session_state.get("mcp_info")
        if mcp_info:
            render_mcp_info(mcp_info)

        st.divider()
        st.caption(
            "演示前端：不包含真实支付、订单、物流、登录或生产级权限系统；"
            "MCP 调用不在此页面直接伪造。"
        )
    finally:
        stale_client.close()


if __name__ == "__main__":
    main()
