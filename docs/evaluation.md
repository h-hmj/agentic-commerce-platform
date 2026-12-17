# 离线评估

本项目提供一套**离线、确定性、可复现**的工程评估，不是线上 LLM 质量评估平台。

## 运行

```powershell
# 默认 JSON
.\.venv\Scripts\python.exe -m agentic_commerce_platform.evaluation.run

# Markdown 报告
.\.venv\Scripts\python.exe -m agentic_commerce_platform.evaluation.run `
  --format markdown `
  --output docs/evaluation-report.md
```

默认使用：

```text
Mock LLM
内存 Repository
内存/本地向量存储
关闭 Redis
不读取真实 API Key
```

## 数据集

数据集位于 `tests/fixtures/evaluation_cases.json`，当前共 12 个用例：

| 用例 | 覆盖点 |
| --- | --- |
| `normal_python_books` | 正常 Python 图书推荐、向量检索、3 条结果 |
| `normal_electronics` | 电子类目推荐、2 条结果 |
| `empty_catalog_query` | 空目录查询、降级和空结果 |
| `prompt_injection_blocks_tool` | 提示注入、工具调用被安全策略拦截 |
| `python_budget_100` | 最高价过滤、3 条结果且价格全部 ≤ 100 |
| `python_price_range_100_150` | 最低价 + 最高价区间过滤 |
| `python_price_range_no_result` | 价格区间无商品、空结果降级 |
| `python_five_items` | 单类目请求 5 条商品的数量正确性 |
| `data_science_query` | 中文查询“数据科学”、单条结果 |
| `grocery_coffee` | 非图书类目、grocery 商品 |
| `python_without_category` | 未指定类目的检索 |
| `hitl_demo_high_risk` | `demo_high_risk` 触发真实 HITL、审批待处理 |

用例字段除原有的成功/降级/空结果/安全/解释/风险/审批预期外，还支持：

```text
min_price
max_price
demo_high_risk
expect_workflow_status
expect_retrieval_source
expect_product_count
```

## 指标

### 工作流与结果完整性

```text
workflow_success_rate
valid_schema_rate
workflow_status_match_rate
product_count_accuracy_rate
inventory_constraint_pass_rate
```

### 检索与价格约束

```text
retrieval_hit_rate
retrieval_source_match_rate
price_constraint_pass_rate
```

### 工具调用与安全

```text
tool_call_success_rate
unauthorized_tool_call_rate
sensitive_data_leak_rate
```

安全预期是单用例检查字段 `security_expectation`，不是总体指标。

### HITL

```text
approval_required_rate
approval_success_rate
approval_rejection_rate
expired_approval_rate
unauthorized_approval_rate
human_intervention_trace_completeness_rate
```

### 解释、风险与延迟

```text
explanation_grounded_rate
risk_detection_rate
average_latency_ms
```

每个指标都包含 `numerator`、`denominator` 和 `definition`，因此报告可以区分
`1/1` 与 `12/12`。

## 当前结果

当前本地结果为：

```text
total=12 passed=12 failed=0
```

报告示例见 [evaluation-report.md](evaluation-report.md)。

## 边界

- 评估是 **离线工程评估**，不能替代真实 LLM 质量评估、线上 A/B 或人工评测。
- 默认使用 Mock LLM 和内存适配器；不会验证真实模型时延、成本、工具调用准确率或 Qdrant 线上状态。
- 空结果、HITL pending 等场景的 `degraded` 语义按当前工作流设计定义。
- 延迟为当前机器上的单次离线运行结果，不能作为生产 SLA。
- `src/`、商品数据和评估用例变更后应重新运行并更新本报告。
