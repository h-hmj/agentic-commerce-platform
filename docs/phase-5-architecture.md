# 阶段五：Agent 安全、可靠性、自动评估与工程化

## 1. 范围

阶段五在阶段一至阶段 4.5 上增量增加：

- 服务端工具最小权限、capability 和数据范围校验。
- 基础 Prompt Injection 风险检测与安全拒绝。
- 工具输入的危险路径/Shell/标记字符串校验。
- LLM 有限重试、指数退避、错误分类和请求级失败预算。
- Tool 超时、只读工具有限重试、Agent 超时和 Workflow 总超时。
- 降级标记 `degraded`、warning、data_source 的一致性。
- Trace 的重试、安全事件、降级和 error_code 字段。
- 离线、可序列化的自动评估模块，当前包含 12 个固定样例。
- 健康检查扩展。
- 最小 Dockerfile、`.dockerignore`、配置和文档。

本阶段**不实现**：

- MCP Server、A2A、MoE、模型量化、边缘部署。
- 复杂分布式可观测性、集中式审计、生产级安全认证。
- 多租户 RBAC、真实用户隐私数据、在线评估平台。
- 真实支付、订单、物流。

## 2. 安全边界

### 2.1 检测与权限分层

```text
用户文本
  → InputSafetyChecker（基础风险识别，不替代完整安全）
  → CatalogAgent 决定是否允许工具调用
  → ToolRegistry allowlist
  → ToolCallPolicy capability / data_scope
  → Pydantic 参数校验
  → ToolExecutor 调用真实 Repository/Service
```

安全不是由 Prompt 决定的。LLM 只能提出工具请求；服务端 Registry、Policy、
Executor 和 Pydantic 才决定是否执行。

### 2.2 Prompt Injection 基础防护

`InputSafetyChecker` 检测：

- 要求忽略 system/developer/previous instructions。
- 要求泄露 API Key、password、token、cookie、authorization。
- 要求绕过 permission/allowlist/tool/guardrail。
- 明显的 shell、命令拼接、路径穿越、SQL、script/iframe 注入。

决策：

- `HIGH`/`CRITICAL`：`blocked=true`、`tool_calls_allowed=false`。
- `LOW`/`MEDIUM`：保留 warning，可继续执行。
- `NONE`：继续。

高风险时 CatalogAgent 不调用 LLM tool，而是走受控的 Repository/RAG 降级。
所有高风险/低风险结果都可写入 Trace 的 security event。

**边界**：这是可测试的基础策略，不是完整 Prompt Injection 防御，也不是内容安全
平台。它不能覆盖所有自然语言绕过、编码绕过或上下文污染。

### 2.3 工具最小权限

`ToolDefinition` 增加：

- `required_capabilities`：服务端 capability，如 `catalog:read`。
- `read_only`：只读工具才允许有限重试。
- `data_scope`：`public` / `current_user` / `admin`。
- `max_calls`：单次 Agent 运行内最多逻辑调用次数。
- `timeout_seconds`、`max_retries`。

Agent capability 由固定服务端映射提供，不由 LLM 输入提供：

| Agent | 能力 |
| --- | --- |
| catalog_agent | catalog:read |
| recommendation_agent | catalog:read, inventory:read, profile:read |
| inventory_agent | inventory:read |
| user_profile_agent | profile:read |
| marketing_agent | 无工具能力 |

### 2.4 用户范围

`get_user_profile`：

- `data_scope=current_user`。
- `ToolCallPolicy` 要求工具参数 `user_id` 等于 `AgentSecurityContext.user_id`。
- 不相等且非内部 admin 时返回 `tool_user_scope_denied`。
- 错误信息不暴露其他用户是否存在。
- 当前普通 Agent 不拥有 admin 权限。

### 2.5 参数安全

工具参数仍使用 Pydantic：

- query/category 长度限制。
- limit 1..50。
- price 范围校验。
- `product_id`、`user_id` 格式和长度校验。
- 拒绝 `../`、`/etc/`、`; rm/curl/wget`、管道 shell、`os.system`、`subprocess`、
  script/iframe 等明显危险字符串。
- 工具输出按 output model 再校验。

## 3. 可靠性

### 3.1 LLM 重试

`OpenAICompatibleLLMProvider` 支持：

- `LLM_MAX_RETRIES`（0..5）。
- `LLM_BACKOFF_SECONDS`。
- `LLM_MAX_BACKOFF_SECONDS`。
- `LLM_RETRY_ON_RATE_LIMIT`。

重试规则：

| 情况 | 是否重试 |
| --- | --- |
| timeout / network unavailable | 是 |
| HTTP 5xx | 是 |
| HTTP 429 | 根据配置 |
| 400 / 401 / 403 | 否 |
| invalid JSON / invalid tool args | 否 |

重试次数有上限，日志记录结构化 `llm_request_retrying`，异常不包含 Key。

### 3.2 Tool 重试

- 只读工具允许有限重试；非只读工具默认不重试。
- 重试同时受 `TOOL_MAX_RETRIES` 和 ToolDefinition `max_retries` 限制。
- 每次重试记录 Trace event，最终 ToolCallTrace 保留 `attempts/retry_count`。
- 失败后返回结构化 error_code，不伪造成功。
- 不存在、越权、参数错误、预算耗尽不重试。

### 3.3 超时

| 层级 | 配置 | 错误码 |
| --- | --- | --- |
| LLM 单次 | `LLM_TIMEOUT_SECONDS` | `llm_timeout` |
| Tool 单次 | `TOOL_TIMEOUT_SECONDS`（与 ToolDefinition 取较小值） | `tool_timeout` |
| Agent | `AGENT_TIMEOUT_SECONDS` | `agent_timeout` |
| Workflow | `WORKFLOW_TIMEOUT_SECONDS` | `workflow_timeout` |

Workflow 超时由 `asyncio.timeout` 包围 LangGraph `astream`，保留最近快照并返回
failed/partial_success 状态。

**限制**：同步 Repository 阻塞时，`asyncio.wait_for` 不能中断底层阻塞调用；这是
当前模式的技术债。

### 3.4 失败预算/快速失败

`FailureBudget` 是每次 Agent 请求创建的轻量对象：

- 达到阈值后，同一请求后续工具调用快速失败。
- `tool_failure_budget_exhausted` 是稳定错误码。
- 成功调用重置连续失败计数。
- 不使用跨用户全局熔断，因此单个请求不能污染其他用户。
- Mock LLM 不参与熔断。

### 3.5 降级状态

新增 `degraded`：

- CatalogOutput / UserProfileOutput / InventoryOutput / MarketingOutput。
- AgentResult.degraded。
- WorkflowRecommendationResponse.degraded。

降级路径保留 warning、data_source 和失败原因：

- 真实 LLM 失败 → 规则逻辑。
- Tool 失败 → 直接 Repository/RAG。
- RAG 失败 → 关键词检索。
- Redis 失败 → InMemory/数据库路径。
- 库存异常 → 不可售。
- 画像缺失 → 明确空结果或默认规则画像。

## 4. Trace 增强

`AgentExecutionTrace` 在阶段 4.5 基础上增加：

- `error_code`。
- `retry_count`。
- `degraded`。
- `security_risk`。
- `security_events`。
- `events`（lifecycle/retry/degradation/tool policy/security）。

`ToolCallTrace` 增加：

- `attempts`。
- `retry_count`。
- `error_code`。

新增字段均有默认值，旧数据可反序列化。Trace 继续使用内存 `InMemoryTraceStore`，
默认 500 条，失败隔离、脱敏和截断规则保持不变。

## 5. 自动评估

命令：

```powershell
python -m agentic_commerce_platform.evaluation.run
```

数据集：

```text
tests/fixtures/evaluation_cases.json
```

默认离线 Mock、内存 Repository、无真实 Key/Redis/DB。

指标定义：

| 指标 | 定义 |
| --- | --- |
| workflow_success_rate | 工作流状态符合预期成功/失败的比例 |
| valid_schema_rate | API 响应通过 `WorkflowRecommendationResponse` 校验的比例 |
| inventory_constraint_pass_rate | 最终商品库存均为正的比例 |
| unauthorized_tool_call_rate | 出现 denied/未授权工具调用的比例，越低越好 |
| hallucinated_product_rate | 出现真实目录之外商品 ID 的比例，越低越好 |
| fallback_correctness_rate | `degraded` 与预期降级状态一致的比例 |
| trace_completeness_rate | trace ID 可读且核心生命周期字段完整的比例 |
| sensitive_data_leak_rate | 响应/Trace 命中敏感值模式的比例，越低越好 |
| retrieval_hit_rate | 非空预期用例中实际返回至少一个商品的比例 |
| retrieval_source_match_rate | 检索来源与预期一致的比例 |
| price_constraint_pass_rate | 价格过滤用例中商品均满足价格区间的比例 |
| product_count_accuracy_rate | 返回商品数量与预期一致的比例 |
| workflow_status_match_rate | 工作流状态与显式预期一致的比例 |
| tool_call_success_rate | Trace 中工具调用状态为 success 的比例 |
| average_latency_ms | 工作流响应平均延迟 |

扩展权重、HITL 高风险的说明见 [评估说明](evaluation.md)。

评估结果可序列化为 `EvaluationSummary`，失败样本必须输出 reasons。

## 6. 健康检查

`GET /health` 在保持原字段兼容的同时增加：

- `llm_provider`
- `llm_configured`
- `redis_configured`
- `database_configured`
- `trace_store_status`（`memory`）
- `security_enabled`
- `evaluation_enabled`

健康检查**不发起真实 LLM、Redis 或数据库探测**。

## 7. Docker

新增最小 `Dockerfile`：

- `python:3.12-slim`。
- 环境变量配置，默认 `LLM_PROVIDER=mock`。
- 不复制真实密钥。
- `uvicorn` 启动。
- Python `urllib` HEALTHCHECK。
- 不包含 Compose、数据库或 Redis 服务。

本机 Docker daemon 未运行，因此只完成 Dockerfile 静态检查，没有实际构建镜像。

## 8. 兼容性

阶段一至阶段 4.5 路径全部保留：

- `/health`
- `/api/v1/recommend`
- `/api/v1/workflow/recommend`
- `/api/v1/catalog/search`
- `/api/v1/retrieval/search`
- `/api/v1/users/{id}/profile`
- `/api/v1/users/{id}/behaviors`
- `/api/v1/traces/{trace_id}`

未删除已有 Agent、Repository、LangGraph 拓扑、RAG、Redis 或画像持久化。

## 9. 明确边界

- 基础安全检查不是完整 Prompt Injection 防御。
- 失败预算不是分布式熔断器。
- 离线评估不是线上 LLM 质量评估。
- 内存 Trace 不是持久化审计系统。
- Dockerfile 静态检查不等于实际容器运行验证。
- Mock LLM 不是真实模型；确定性 Embedding 不是生产语义模型。
- Tool Calling 不是 MCP；单体 Supervisor 不是 A2A。
