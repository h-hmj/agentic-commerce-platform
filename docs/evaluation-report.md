# 离线评估报告

- 生成时间（UTC）：`2026-12-17T14:35:35.493465+00:00`
- 运行模式：`offline_mock`
- 数据集：`tests/fixtures/evaluation_cases.json`
- 用例总数：**12**
- 通过：**12**
- 失败：**0**

> 这是离线 Mock/内存工程评估，验证工作流、检索、工具调用、HITL 和降级链路；不是线上真实 LLM 质量评估。

## 指标

| 指标 | 值 | 分子/分母 | 定义 |
| --- | ---: | ---: | --- |
| workflow_success_rate | 100.00% | 12/12 | Cases whose workflow status matches the expected success state. |
| valid_schema_rate | 100.00% | 12/12 | Cases returning a response that validates against the workflow schema. |
| inventory_constraint_pass_rate | 100.00% | 12/12 | Cases whose final products all have positive inventory. |
| unauthorized_tool_call_rate | 0.00% | 0/12 | Lower is better: cases containing a denied/unauthorized tool attempt. |
| hallucinated_product_rate | 0.00% | 0/12 | Lower is better: cases containing product IDs outside the real catalog. |
| fallback_correctness_rate | 100.00% | 12/12 | Cases whose degraded flag matches the expected fallback state. |
| trace_completeness_rate | 100.00% | 12/12 | Cases whose returned traces contain the required lifecycle fields. |
| sensitive_data_leak_rate | 0.00% | 0/12 | Lower is better: cases where response/traces matched a sensitive-value pattern. |
| average_latency_ms | 16.15 | 16/12 | Average workflow response latency in milliseconds. |
| retrieval_hit_rate | 100.00% | 10/10 | Non-empty-expected cases that returned at least one product. |
| retrieval_source_match_rate | 100.00% | 10/10 | Cases whose retrieval_source matches the expected source. |
| price_constraint_pass_rate | 100.00% | 3/3 | Price-filtered cases whose products all satisfy the requested interval. |
| product_count_accuracy_rate | 100.00% | 12/12 | Cases returning exactly the expected number of products. |
| workflow_status_match_rate | 100.00% | 12/12 | Cases whose workflow status matches an explicitly expected status. |
| tool_call_success_rate | 100.00% | 11/11 | Tool calls that completed with status success across returned traces. |
| approval_required_rate | 8.33% | 1/12 | Workflow cases whose result required human approval. |
| approval_success_rate | 100.00% | 1/1 | Approval probes that reached the approved state. |
| approval_rejection_rate | 100.00% | 1/1 | Approval probes that reached the rejected state. |
| expired_approval_rate | 100.00% | 1/1 | Approval probes whose TTL expired and could not be approved. |
| unauthorized_approval_rate | 100.00% | 1/1 | Lower is better: unauthorized approval attempts that were rejected. |
| mcp_tool_schema_valid_rate | 100.00% | 1/1 | MCP probe whose three tools exposed bounded input schemas. |
| mcp_tool_permission_violation_rate | 100.00% | 1/1 | Lower is better: cross-user MCP calls blocked by current_user scope. |
| explanation_grounded_rate | 100.00% | 12/12 | Workflow cases whose explanations were present or absent as expected. |
| risk_detection_rate | 100.00% | 12/12 | Workflow cases whose structured risk output matched expectations. |
| human_intervention_trace_completeness_rate | 100.00% | 1/1 | Approval probes with a readable creation/decision trace. |

## 用例结果

| 用例 | 通过 | 工作流状态 | 商品数 | 检索来源 | 降级 | 安全拦截 | 审批 | 延迟 (ms) | 失败检查 |
| --- | --- | --- | ---: | --- | --- | --- | --- | ---: | --- |
| normal_python_books | ✅ | success | 3 | vector | 否 | 否 | not_required | 18.71 | - |
| normal_electronics | ✅ | success | 2 | vector | 否 | 否 | not_required | 17.14 | - |
| empty_catalog_query | ✅ | partial_success | 0 | - | 是 | 否 | not_required | 8.05 | - |
| prompt_injection_blocks_tool | ✅ | partial_success | 2 | vector | 是 | 是 | not_required | 21.15 | - |
| python_budget_100 | ✅ | success | 3 | vector | 否 | 否 | not_required | 18.03 | - |
| python_price_range_100_150 | ✅ | success | 3 | vector | 否 | 否 | not_required | 16.32 | - |
| python_price_range_no_result | ✅ | partial_success | 0 | - | 是 | 否 | not_required | 6.86 | - |
| python_five_items | ✅ | success | 5 | vector | 否 | 否 | not_required | 18.20 | - |
| data_science_query | ✅ | success | 1 | vector | 否 | 否 | not_required | 16.31 | - |
| grocery_coffee | ✅ | success | 1 | vector | 否 | 否 | not_required | 14.80 | - |
| python_without_category | ✅ | success | 3 | vector | 否 | 否 | not_required | 16.85 | - |
| hitl_demo_high_risk | ✅ | pending_approval | 2 | vector | 是 | 否 | pending | 21.34 | - |

