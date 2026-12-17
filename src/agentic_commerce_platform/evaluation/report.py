"""Render offline evaluation summaries as a human-readable Markdown report."""

from __future__ import annotations

from agentic_commerce_platform.evaluation.models import (
    EvaluationMetric,
    EvaluationSummary,
)

__all__ = ["render_markdown"]


def _escape(value: object) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")


def _metric_value(metric: EvaluationMetric) -> str:
    if metric.name.endswith("_ms"):
        return f"{metric.value:.2f}"
    return f"{metric.value:.2%}"


def render_markdown(summary: EvaluationSummary) -> str:
    """Return a deterministic Markdown structure for a summary object."""
    dataset_path = summary.dataset_path.replace("\\", "/")
    lines = [
        "# 离线评估报告",
        "",
        f"- 生成时间（UTC）：`{summary.generated_at.isoformat()}`",
        f"- 运行模式：`{summary.mode}`",
        f"- 数据集：`{dataset_path}`",
        f"- 用例总数：**{summary.total}**",
        f"- 通过：**{summary.passed}**",
        f"- 失败：**{summary.failed}**",
        "",
        "> 这是离线 Mock/内存工程评估，验证工作流、检索、工具调用、HITL 和降级链路；"
        "不是线上真实 LLM 质量评估。",
        "",
        "## 指标",
        "",
        "| 指标 | 值 | 分子/分母 | 定义 |",
        "| --- | ---: | ---: | --- |",
    ]
    for metric in summary.metrics:
        lines.append(
            "| {name} | {value} | {numerator}/{denominator} | {definition} |".format(
                name=_escape(metric.name),
                value=_metric_value(metric),
                numerator=metric.numerator,
                denominator=metric.denominator,
                definition=_escape(metric.definition),
            )
        )

    lines.extend(
        [
            "",
            "## 用例结果",
            "",
            "| 用例 | 通过 | 工作流状态 | 商品数 | 检索来源 | 降级 | 安全拦截 | 审批 | 延迟 (ms) | 失败检查 |",
            "| --- | --- | --- | ---: | --- | --- | --- | --- | ---: | --- |",
        ]
    )
    for result in summary.results:
        failed_checks = [
            name
            for name, passed in result.checks.items()
            if not passed and name != "approval_required_actual"
        ]
        lines.append(
            "| {case_id} | {passed} | {status} | {count} | {source} | {degraded} | "
            "{security} | {approval} | {latency:.2f} | {failed} |".format(
                case_id=_escape(result.case_id),
                passed="✅" if result.passed else "❌",
                status=_escape(result.workflow_status or "-"),
                count=len(result.product_ids),
                source=_escape(result.retrieval_source or "-"),
                degraded="是" if result.degraded else "否",
                security="是" if result.security_blocked else "否",
                approval=_escape(result.approval_status or "-"),
                latency=result.latency_ms,
                failed=", ".join(failed_checks) or "-",
            )
        )

    if summary.failed:
        failed_results = [result for result in summary.results if not result.passed]
        lines.extend(["", "## 失败详情", ""])
        for result in failed_results:
            reasons = "; ".join(result.reasons) or "未提供原因"
            lines.append(f"- `{result.case_id}`: {reasons}")

    lines.append("")
    return "\n".join(lines)
