"""Pure formatting helpers and Streamlit renderers.

The frontend only displays JSON returned by the HTTP API. It does not import
backend Agents, repositories, databases, or tool executors.
"""

from __future__ import annotations

from typing import Any

import streamlit as st

from frontend.models import SENSITIVE_KEYS

__all__ = [
    "redact_mapping",
    "render_explanations",
    "render_health",
    "render_mcp_info",
    "render_profile",
    "render_products",
    "render_risk",
    "render_trace",
    "render_workflow",
    "truncate",
]


def truncate(value: Any, limit: int = 400) -> str:
    """Render a bounded string; never renders full trace payloads."""
    text = value if isinstance(value, str) else str(value)
    if len(text) <= limit:
        return text
    return text[: max(0, limit - 1)] + "…"


def redact_mapping(value: Any, *, depth: int = 0) -> Any:
    """Recursively remove sensitive keys before debug rendering."""
    if depth > 6:
        return "<truncated>"
    if isinstance(value, dict):
        return {
            str(key): (
                "<redacted>"
                if str(key).casefold() in SENSITIVE_KEYS
                else redact_mapping(item, depth=depth + 1)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_mapping(item, depth=depth + 1) for item in value[:50]]
    if isinstance(value, str):
        return truncate(value, 1000)
    return value


def _badge(label: str, color: str) -> None:
    st.markdown(
        f"<span style='background:{color};color:white;padding:2px 8px;"
        f"border-radius:4px;font-size:0.8rem'>{label}</span>",
        unsafe_allow_html=True,
    )


def render_health(health: dict[str, Any]) -> None:
    """Render system status without exposing configuration secrets."""
    st.subheader("系统状态")
    cols = st.columns(4)
    cols[0].metric("API", health.get("status", "unknown"))
    cols[1].metric("LLM", health.get("llm_provider", "unknown"))
    cols[2].metric("MCP", "enabled" if health.get("mcp_enabled") else "disabled")
    cols[3].metric("HITL", "enabled" if health.get("hitl_enabled") else "disabled")
    st.caption(
        "Mock LLM："
        + ("是" if health.get("llm_provider") == "mock" else "否")
        + f" · Redis：{'启用' if health.get('redis_configured') else '未启用'}"
        + f" · Trace：{health.get('trace_store_status', 'unknown')}"
        + f" · 数据：{'database' if health.get('database_configured') else 'demo'}"
    )


def render_profile(profile: dict[str, Any]) -> None:
    """Render non-sensitive profile facts."""
    st.subheader("用户画像")
    st.write(
        {
            "user_id": profile.get("user_id"),
            "segments": profile.get("segments", []),
            "preferred_categories": profile.get("preferred_categories", []),
            "recent_interests": profile.get("recent_interests", []),
            "price_range": profile.get("price_range", {}),
            "profile_source": profile.get("profile_source"),
            "memory_source": profile.get("memory_source"),
            "data_source": profile.get("data_source"),
            "degraded": profile.get("degraded", False),
        }
    )
    if profile.get("warnings"):
        st.warning("画像警告：" + ", ".join(map(str, profile["warnings"])))
    st.caption("画像只用于演示，不展示或保存真实隐私数据。")


def render_workflow(workflow: dict[str, Any]) -> None:
    """Render the completed or pending workflow summary."""
    st.subheader("工作流状态")
    columns = st.columns(4)
    columns[0].metric("状态", workflow.get("workflow_status", "unknown"))
    columns[1].metric("降级", "是" if workflow.get("degraded") else "否")
    columns[2].metric("需要审批", "是" if workflow.get("approval_required") else "否")
    columns[3].metric("商品数", len(workflow.get("products", [])))
    st.caption(
        f"request_id={workflow.get('request_id')} · "
        f"approval_id={workflow.get('approval_id') or '-'} · "
        f"approval_status={workflow.get('approval_status', 'not_required')}"
    )
    if workflow.get("warnings"):
        st.warning("警告：" + ", ".join(map(str, workflow["warnings"])))
    if workflow.get("errors"):
        st.error("错误：" + ", ".join(map(str, workflow["errors"])))
    trace_ids = workflow.get("trace_ids", [])
    if trace_ids:
        st.caption("trace_ids: " + ", ".join(map(str, trace_ids)))
    st.caption("页面展示的是请求完成后的工作流摘要，不是伪造的实时流式进度。")


def render_products(products: list[dict[str, Any]], explanations: dict[str, Any]) -> None:
    """Render products and their rule-based explanations."""
    st.subheader("推荐商品")
    if not products:
        st.info("后端返回空商品列表。这不是推荐成功，请查看 warnings。")
        return
    for product in products:
        product_id = product.get("product_id", "?")
        with st.expander(
            f"{product.get('name', '未命名')} · {product_id} · ¥{product.get('price', '?')}",
            expanded=len(products) <= 3,
        ):
            cols = st.columns(4)
            cols[0].write(f"类目：{product.get('category', '-')}")
            cols[1].write(f"库存：{product.get('stock', '-')}")
            cols[2].write(
                f"可售：{'是' if int(product.get('stock') or 0) > 0 else '否'}"
            )
            cols[3].write(
                "低库存" if int(product.get("stock") or 0) <= 3 else "库存正常"
            )
            if product.get("tags"):
                st.write("标签：" + ", ".join(map(str, product["tags"])))
            explanation = explanations.get(product_id)
            if explanation:
                st.markdown("**规则解释**")
                st.write(
                    {
                        "reasons": explanation.get("reasons", []),
                        "matched_profile_tags": explanation.get(
                            "matched_profile_tags", []
                        ),
                        "matched_product_tags": explanation.get(
                            "matched_product_tags", []
                        ),
                        "price_reason": explanation.get("price_reason"),
                        "inventory_reason": explanation.get("inventory_reason"),
                        "retrieval_source": explanation.get("retrieval_source"),
                        "rule_version": explanation.get("rule_version"),
                        "explanation_source": explanation.get("explanation_source"),
                    }
                )
            else:
                st.warning("该商品没有解释；不会用前端编造事实补全。")


def render_explanations(explanations: dict[str, Any]) -> None:
    """Render explanation metadata at page level."""
    st.subheader("推荐解释")
    st.caption(
        "规则型解释，不是 LLM 自由生成事实；来源是画像、商品、检索和规则命中。"
    )
    if not explanations:
        st.info("没有可用解释。推荐主流程仍以商品和风险信息为准。")
        return
    st.write(f"已生成解释的商品数：{len(explanations)}")


def render_risk(risk: dict[str, Any] | None) -> None:
    """Render risk level with text, colors, codes, and source."""
    st.subheader("风险评估")
    if not risk:
        st.info("后端没有返回 risk_assessment；本页面不推断风险等级。")
        return
    level = str(risk.get("level", "unknown"))
    text = {
        "low": "低风险：可以继续演示。",
        "medium": "中风险：请阅读 warnings。",
        "high": "高风险：需要人工关注。",
        "critical": "严重风险：需要人工关注。",
    }.get(level, f"风险等级：{level}")
    if level in {"high", "critical"}:
        st.error(text)
    elif level == "medium":
        st.warning(text)
    else:
        st.success(text)
    st.write(
        {
            "risk_level": level,
            "risk_codes": risk.get("risk_codes", []),
            "warnings": risk.get("warnings", []),
            "data_source": risk.get("data_source"),
            "requires_approval": risk.get("requires_approval"),
            "approval_id": risk.get("approval_id"),
        }
    )


def render_trace(trace: dict[str, Any]) -> None:
    """Render one trace and its tool calls with bounded/redacted summaries."""
    with st.expander(
        f"{trace.get('agent_name', '?')} · {trace.get('status', '?')} · "
        f"{trace.get('trace_id', '?')[:12]}",
        expanded=False,
    ):
        st.write(
            {
                "trace_id": trace.get("trace_id"),
                "workflow_id": trace.get("workflow_id"),
                "status": trace.get("status"),
                "latency_ms": trace.get("latency_ms"),
                "used_mock_llm": trace.get("used_mock_llm"),
                "used_real_llm": trace.get("used_real_llm"),
                "data_source": trace.get("data_source"),
                "degraded": trace.get("degraded"),
                "error_code": trace.get("error_code"),
                "warnings": trace.get("warnings", []),
            }
        )
        for call in trace.get("tool_calls", []):
            st.markdown(f"**Tool: {call.get('tool_name', '?')}**")
            st.write(
                {
                    "status": call.get("status"),
                    "success": call.get("success", call.get("status") == "success"),
                    "latency_ms": call.get("latency_ms"),
                    "attempts": call.get("attempts"),
                    "error_code": call.get("error_code"),
                    "arguments": truncate(
                        redact_mapping(call.get("arguments_summary", {})),
                        600,
                    ),
                    "output": truncate(
                        redact_mapping(call.get("output_summary", {})),
                        600,
                    ),
                }
            )
        if trace.get("events"):
            st.caption(
                "events: "
                + ", ".join(
                    truncate(event.get("event_type", "?"), 60)
                    for event in trace["events"][:20]
                )
            )


def render_mcp_info(info: dict[str, Any]) -> None:
    """Render backend-provided MCP metadata, never a fabricated MCP call."""
    st.subheader("MCP 信息")
    st.write(
        {
            "enabled": info.get("enabled"),
            "transport": info.get("transport"),
            "user_id": info.get("user_id"),
            "note": info.get("note"),
        }
    )
    tools = info.get("tools", [])
    if not tools:
        st.info("后端没有返回 MCP 工具元数据。")
        return
    for tool in tools:
        with st.expander(tool.get("name", "?")):
            st.write(
                {
                    "description": tool.get("description"),
                    "required_capabilities": tool.get("required_capabilities", []),
                    "data_scope": tool.get("data_scope"),
                    "read_only": tool.get("read_only"),
                }
            )
            st.code(
                truncate(redact_mapping(tool.get("input_schema", {})), 1200),
                language="json",
            )
    st.caption(
        "本页面只读取后端 ToolRegistry 元数据；MCP 工具调用由独立 MCP Server 执行，"
        "不是这里的普通 HTTP API。"
    )
