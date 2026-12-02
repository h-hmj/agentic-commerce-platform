# 阶段 4.5：真实 LLM、Tool Calling 与 Agent 执行轨迹

> 这是阶段 4.5 完成时的架构记录。阶段五已增加基础 Prompt Injection 检测、
> capability/user-scope、LLM/Tool/Agent/Workflow 超时重试、失败预算、降级标记、
> Trace 事件和离线评估；请同时阅读
> [阶段五架构](phase-5-architecture.md)。阶段 4.5 的 Provider、Tool Calling 和
> Trace 能力仍然保留。

## 1. 范围

阶段 4.5 在阶段一至阶段四之上增量增加：

- 可配置的真实 OpenAI-compatible LLM Provider。
- 保留默认离线 `MockLLMProvider`。
- 结构化工具定义、工具注册表、权限校验、参数校验、执行和调用预算。
- `search_catalog`、`check_inventory`、`get_user_profile` 三个工具。
- `CatalogAgent` 的 LLM 工具选择流程和安全降级。
- Agent 与工具的进程内执行轨迹。
- `GET /api/v1/traces/{trace_id}`。
- 离线测试、真实 HTTP 协议 Mock 测试和文档。

不包含：

- MCP Server、A2A、Agent 间自主协商。
- 完整 Prompt Injection 防御或安全平台。
- 分布式追踪、持久化 Trace、Prometheus/OpenTelemetry 平台。
- 生产级 SLA、真实模型质量评估。
- 将推荐最终排序交给 LLM。

## 2. LLM 抽象

### 2.1 既有接口

阶段一至阶段四的 `LLMProvider.generate()` 保持不变。Agent 仍然只通过构造函数
获得 Provider，不创建全局 LLM。

### 2.2 新增接口

```python
class ToolCallingProvider(Protocol):
    async def complete_with_tools(
        self,
        messages: list[LLMMessage],
        tools: list[dict[str, Any]],
        *,
        metadata: dict[str, Any] | None = None,
    ) -> LLMCompletion: ...
```

`LLMCompletion` 包含：

- `content`
- `tool_calls: list[LLMToolCall]`
- `finish_reason`
- `provider`
- `model`
- `usage`

模拟实现和真实实现都遵守该协议。Provider 只负责协议通信，不执行业务工具。

### 2.3 Provider 对比

| Provider | 网络 | 配置 | 用途 |
| --- | --- | --- | --- |
| `MockLLMProvider` | 无 | 无 | 默认开发/测试/离线演示 |
| `OpenAICompatibleLLMProvider` | 有 | API Key、Base URL、Model | 真实 OpenAI-compatible API |

Mock 的 `generate()` 仍返回固定文本。它的 `complete_with_tools()` 支持：

- 测试注入的 queued `LLMCompletion`；
- 测试注入的异常；
- 默认从 JSON 用户消息生成确定性的 `search_catalog` 调用。

默认 Mock 生成的是协议级 tool call，仍然不是真实大模型推理。

### 2.4 配置

```env
LLM_PROVIDER=mock
LLM_TIMEOUT_SECONDS=20
LLM_API_KEY=
LLM_BASE_URL=
LLM_MODEL=mock-llm-v1
```

真实 Provider：

```env
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.example.com/v1
LLM_MODEL=your-model-name
LLM_API_KEY=
LLM_TIMEOUT_SECONDS=20
```

缺少 Key、Base URL 或真实 Model 时，`build_llm_provider()` 抛出
`ConfigurationError`，不会退回并伪造真实调用。

### 2.5 HTTP 错误映射

| 情况 | 稳定错误码 |
| --- | --- |
| 请求超时 | `llm_timeout` |
| HTTP 429 | `llm_rate_limited` |
| 其他非 2xx | `llm_http_error` |
| 网络不可用 | `llm_unavailable` |
| JSON/结构/tool 参数非法 | `llm_invalid_response` |

错误消息不包含 API Key、请求 Prompt 或完整提供方响应体。

## 3. 工具抽象

### 3.1 模型

`ToolDefinition` 是不可变元数据：

- `name`
- `description`
- `input_model: type[BaseModel]`
- `output_model: type[BaseModel]`
- `allowed_agents: frozenset[str]`
- `timeout_seconds`
- `llm_schema()`

具体工具继承 `BaseTool` 并实现：

```python
async def run(self, payload: BaseModel) -> BaseModel
```

### 3.2 Schema

所有工具输入/输出都使用 Pydantic：

- `SearchCatalogInput` / `SearchCatalogOutput`
- `CheckInventoryInput` / `CheckInventoryOutput`
- `GetUserProfileInput` / `GetUserProfileOutput`

输入校验在 Executor 中执行；输出会再次按 `output_model` 校验。工具不能返回
任意字典绕过结构约束。

### 3.3 注册表

`ToolRegistry`：

- `register(tool)`：拒绝非法名称、重复名称、无 allowlist 的工具；
- `get(name)`：不存在时抛 `ToolNotFoundError`；
- `ensure_allowed(tool, agent)`：越权时抛 `ToolPermissionError`；
- `for_agent(agent)`：只返回该 Agent 可见的工具；
- `schemas_for_agent(agent)`：生成 OpenAI-compatible function schemas。

工具实例和依赖都由组合根显式创建，不使用全局 Repository/Agent/LLM。

### 3.4 执行器

`ToolExecutor.execute()` 的顺序：

```text
call budget
  → registry lookup
  → agent permission
  → input Pydantic validation
  → asyncio.wait_for(tool.run(...), tool.timeout)
  → output Pydantic validation
  → trace record
  → ToolExecutionResult
```

失败码：

- `tool_call_limit_exceeded`
- `tool_not_found`
- `tool_permission_denied`
- `tool_invalid_arguments`
- `tool_timeout`
- `tool_execution_failed`

工具执行失败只返回结构化失败，不抛出未处理异常。Trace 记录失败也不会改变工具结果。

## 4. 当前工具

| 工具 | 允许 Agent | 数据来源 | 关键行为 |
| --- | --- | --- | --- |
| `search_catalog` | `catalog_agent` | Repository + RAG | 查询、类目、价格、库存过滤；不硬编码商品 |
| `check_inventory` | `recommendation_agent`, `inventory_agent` | InventoryRepository | 缺失库存 `found=false`，不默认有货 |
| `get_user_profile` | `recommendation_agent` | ProfileService/Repository/Memory | 未知用户 `found=false`，不由 LLM 编造 |

### `search_catalog`

输入：

```text
query, category, min_price, max_price, limit, in_stock_only
```

输出：

```text
products, matched_count, source, retrieval_source,
retrieval_scores, warnings
```

有 RAG 时调用 `RetrievalService`；否则调用 `CatalogRepository.search`。有库存过滤
时调用 `InventoryRepository.get_stock_levels`，缺失库存视为不可售。

### `check_inventory`

输出明确包含：

- `found`
- `stock: int | None`
- `available`
- `low_stock`
- `low_stock_threshold`
- `source`
- `warnings`

### `get_user_profile`

优先复用 `ProfileService`。如果有 `UserRepository` 则检查用户存在；否则用
`ProfileService.has_known_user_data()` 检查行为、缓存或持久画像。未知用户返回
`found=false`，不返回伪造的默认画像。

## 5. CatalogAgent 工具调用流程

仅当以下条件同时满足时启用：

1. CatalogAgent 注入了 `ToolRegistry`；
2. 注入了 `ToolExecutor`；
3. LLM 实现 `ToolCallingProvider`；
4. 查询非空；
5. 注册表返回至少一个可见工具。

流程：

```text
CatalogInput
  → build system + JSON user messages
  → provider.complete_with_tools(messages, tools)
  → if no tool_calls: fallback
  → for each call:
        ToolExecutor.execute(...)
  → if no successful search_catalog:
        fallback
  → validate SearchCatalogOutput
  → CatalogOutput
  → AgentResult
```

限制：

- 默认 `max_tool_calls=2`。
- 工具调用不能访问未注册工具。
- 工具调用不能绕过库存、价格、上下架过滤。
- LLM 只选择工具和提供解释；最终商品来自 Repository/RAG。
- 推荐最终排序仍由 `RecommendationAgent` 的规则完成。

## 6. 执行轨迹

### 6.1 模型

`AgentExecutionTrace` 字段：

- `trace_id`
- `workflow_id`（通常为 request_id）
- `user_id`
- `agent_name`
- `started_at` / `ended_at` / `latency_ms`
- `input_summary`
- `output_summary`
- `status`
- `tool_calls: list[ToolCallTrace]`
- `error_type` / `error_message`
- `warnings`
- `used_mock_llm` / `used_real_llm`
- `data_source`

`ToolCallTrace` 字段：

- `tool_name`
- `arguments_summary`
- `output_summary`
- `started_at` / `ended_at` / `latency_ms`
- `status`
- `error_type` / `error_message`
- `warnings`

### 6.2 存储

`InMemoryTraceStore`：

- 默认最多 500 条；
- 先进先出淘汰；
- 只存在当前进程内存；
- 不写数据库，不要求新增 Alembic 迁移。

### 6.3 脱敏

`summarize_payload()`：

- 对 `api_key`、`password`、`secret`、`token`、`authorization`、
  `database_url`、`redis_url` 等键替换为 `[REDACTED]`；
- 字符串截断；
- 列表最多保留 8 项；
- 字典最多保留 8 个键；
- 不保存完整 Prompt、API Key 或完整用户隐私数据。

### 6.4 失败隔离

- `TraceRecorder.start_agent()` 失败返回 `None`；
- `finish_agent()` 和 `record_tool_call()` 捕获异常并记录 warning；
- Trace 存储故障不会改变 AgentResult；
- `AgentResult.trace_id` 即使存储失败仍可返回。

## 7. API

`GET /api/v1/traces/{trace_id}`：

- 返回 `AgentExecutionTrace`；
- 不存在返回统一错误包络中的 404；
- 不返回敏感字段；
- 内存轨迹在进程重启后丢失。

工作流响应的 `agent_results[*].trace_id` 和顶层 `trace_ids` 可用于查询。

## 8. 兼容性

- `/api/v1/recommend` 仍是阶段一 skeleton。
- `/api/v1/workflow/recommend`、`/catalog/search`、`/retrieval/search`、
  `/users/{id}/profile`、`/users/{id}/behaviors` 保持。
- 阶段四 Redis/RAG/画像逻辑未删除。
- LangGraph 拓扑未改。
- `AgentResult.success/error` 语义未改；只新增可选 `trace_id`。
- 工作流响应只新增 `trace_ids`。

## 9. 错误与降级

| 失败 | 行为 |
| --- | --- |
| LLM 不可用/超时/限流/结构非法 | CatalogAgent 回退直接 RAG/Repository，warning |
| Tool 不存在/越权/参数错误/超时/异常 | Executor 返回失败；CatalogAgent 回退，warning |
| 工具调用超过预算 | 结构化失败；已成功的搜索结果可继续使用 |
| 库存记录缺失 | `found=false`、`available=false`；不默认有货 |
| 用户不存在 | `found=false`；不由 LLM 编造 |
| Trace 记录/存储失败 | 记录日志；主流程继续 |
| Redis/数据库失败 | 保留阶段四安全降级 |

## 10. 测试

默认测试不访问网络、不要求真实 API Key/Redis/PostgreSQL/外部向量库。

真实 Provider 的 HTTP 协议通过 `httpx.MockTransport` 测试，包括：

- 请求头和 payload；
- 文本响应；
- tool call 参数解析；
- 超时；
- 429；
- 非法 JSON 和非法 tool 参数。

真实 Redis 集成测试仍通过 `RUN_REDIS_INTEGRATION=1` 显式开启。

## 11. 明确边界

- 这是 OpenAI-compatible Tool Calling 协议实现，不是 MCP。
- 没有 A2A、Agent 间自主协作或注册中心。
- Mock tool call 不是真实模型推理。
- 执行轨迹不是分布式可观测性平台。
- 基础参数校验和敏感字段脱敏不等于完整 Prompt Injection 防御。
- 没有真实 LLM 端到端质量评估或 SLA。
- 向量仍为确定性哈希 Embedding；不是生产语义模型。
- 工具执行目前以同步 Repository 为主；超时无法中断阻塞中的同步数据库调用。
