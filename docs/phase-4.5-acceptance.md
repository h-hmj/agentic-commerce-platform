# 阶段 4.5 验收记录

> 验收日期：2026-11-30（Asia/Shanghai）
>
> 本文件是阶段 4.5 完成时的历史记录。阶段五已在当前代码上增加安全、可靠性、
> 评估和 Dockerfile，当前全量结果见
> [阶段五验收](phase-5-acceptance.md)。
>
> 结论：阶段 4.5 的离线实现与回归通过；真实 OpenAI-compatible HTTP 协议通过
> `httpx.MockTransport` 验证，没有使用真实 API Key，也没有访问真实 LLM 网络。

## 1. 实际执行结果

### 全量离线测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

实际输出：

```text
262 passed, 1 skipped, 1 warning in 5.80s
```

- 跳过的 1 个测试是可选真实 Redis 集成测试。
- 唯一 warning 是第三方 FastAPI/Starlette TestClient 对 httpx 的弃用提示。

### 真实 Redis 选项

```powershell
$env:RUN_REDIS_INTEGRATION = "1"
.\.venv\Scripts\python.exe -m pytest -q
```

预期：`263 passed, 1 warning`。真实 Redis 已在阶段四验证；本机服务状态为 Running。

### Lint

```powershell
py -3.12 -m ruff check src tests migrations
```

实际结果：

```text
All checks passed!
```

本机未配置 mypy/pyright 类型检查配置，因此未执行类型检查。

### Uvicorn 实际启动验证

阶段 4.5 完成后在 `127.0.0.1:8012` 启动真实 Uvicorn 进程并验证：

```text
GET  /health                          -> healthy
POST /api/v1/recommend                -> status=skeleton, products=0
POST /api/v1/catalog/search           -> products=2, retrieval_source=vector
POST /api/v1/retrieval/search         -> candidates=2
GET  /api/v1/users/u-demo-001/profile -> persisted=true
POST /api/v1/users/u-smoke/behaviors  -> 201
POST /api/v1/workflow/recommend       -> success, products=2, trace_ids=5
GET  /api/v1/traces/{id}              -> 5 个 Agent trace 可查询
GET  /api/v1/traces/not-found         -> 404
```

Catalog trace 显示 `search_catalog` 工具调用、状态 `success`、`used_mock_llm=true`。
验证后已停止 Uvicorn 并确认端口关闭。

### 阶段一至阶段四回归

```powershell
.\.venv\Scripts\python.exe -m pytest tests/regression -q
```

阶段一/二/三兼容测试和阶段四相关回归仍包含在全量测试中并通过。原 API 路径未删除：

- `GET /health`
- `POST /api/v1/recommend`
- `POST /api/v1/workflow/recommend`
- `POST /api/v1/catalog/search`
- `POST /api/v1/retrieval/search`
- `GET /api/v1/users/{user_id}/profile`
- `POST /api/v1/users/{user_id}/behaviors`

## 2. 阶段 4.5 验收项

| 验收项 | 结果 | 证据 |
| --- | --- | --- |
| 可配置真实 LLM Provider | 通过 | `OpenAICompatibleLLMProvider` |
| 默认离线 Mock | 通过 | `LLM_PROVIDER=mock` 默认值 |
| OpenAI-compatible API | 通过 | `/chat/completions`、Bearer 认证、tool_calls |
| 缺少 Key/Base/Model 明确失败 | 通过 | `build_llm_provider` 配置测试 |
| 超时/HTTP/限流/无效响应 | 通过 | `llm_timeout` 等稳定错误码 |
| Mock tool call 协议 | 通过 | `complete_with_tools`、queued responses |
| 工具名称/描述/Schema | 通过 | `ToolDefinition.llm_schema()` |
| 工具注册表 | 通过 | 注册、查找、重复、allowlist |
| 工具输入/输出 Pydantic 校验 | 通过 | 三种工具的 Input/Output |
| 工具权限 | 通过 | `ToolPermissionError` 测试 |
| 工具调用耗时 | 通过 | `ToolExecutionResult.latency_ms` |
| 工具超时 | 通过 | `tool_timeout` 测试 |
| 工具调用预算 | 通过 | `max_tool_calls`、`tool_call_limit_exceeded` |
| 商品搜索工具 | 通过 | `search_catalog` 测试 |
| 库存查询工具 | 通过 | `check_inventory`，缺失明确返回 |
| 用户画像工具 | 通过 | `get_user_profile`，未知用户不编造 |
| Agent 真实使用工具流程 | 通过 | CatalogAgent + Registry + Executor |
| LLM 工具选择失败降级 | 通过 | 回退直接 RAG/Repository |
| 工具参数错误/不存在/越权 | 通过 | 结构化失败 + 安全 fallback |
| 工具异常/Repository 失败 | 通过 | `tool_execution_failed` |
| `AgentExecutionTrace` | 通过 | Agent 和 Tool 字段完整 |
| `GET /api/v1/traces/{id}` | 通过 | 200/404 API 测试 |
| Trace 脱敏 | 通过 | `[REDACTED]` 测试 |
| Trace 记录失败不影响主流程 | 通过 | `BrokenStore` + EchoAgent 测试 |
| 阶段一至阶段四兼容 | 通过 | 全量回归 |
| 无网络/无 API Key 默认测试 | 通过 | 无真实网络调用 |
| 文档更新 | 通过 | README、4.5 架构/验收、阶段四文档 |
| 无硬编码 API Key | 通过 | 源码/测试/示例仅占位符 |
| 未提前实现 MCP/A2A | 通过 | 明确未实现 |

## 3. 新增测试覆盖

- `tests/unit/test_llm_providers.py`
  - Mock 文本和 tool call。
  - Mock queued completion / 失败。
  - 真实 Provider 缺少 Key/Base/Model。
  - MockTransport 文本、tool call、Bearer 头。
  - 超时、429、非法 JSON、非法 tool 参数。
- `tests/unit/test_tools.py`
  - Registry 注册/查找/重复/权限/Schema。
  - Executor 成功、参数错误、未知工具、越权、异常、超时、预算。
  - 商品搜索、库存、画像工具。
  - 默认三工具工厂和 Agent allowlist。
- `tests/unit/test_traces.py`
  - 脱敏、边界、Agent/Tool 记录、有限容量。
  - Trace 存储失败不影响 AgentResult。
- `tests/unit/test_catalog_tool_calling.py`
  - 工具成功和 Trace。
  - 参数错误、未知工具、越权、LLM 不可用、无 tool call。
  - 调用预算和 fallback。
  - 无工具运行时保持阶段四行为。
- `tests/integration/test_phase45_api.py`
  - 工作流返回 trace IDs。
  - `GET /traces/{id}` 200/404。
  - Catalog Trace 包含 `search_catalog` 工具调用和 Mock/真实 LLM 标志。

## 4. 工具清单

| 工具 | 输入 | 输出 | Agent 权限 |
| --- | --- | --- | --- |
| `search_catalog` | query/category/price/limit/in_stock_only | products/source/scores/warnings | catalog_agent |
| `check_inventory` | product_id | found/stock/available/low_stock/source | recommendation_agent, inventory_agent |
| `get_user_profile` | user_id | found/profile/source/warnings | recommendation_agent |

## 5. LLM 配置

默认：

```env
LLM_PROVIDER=mock
LLM_MODEL=mock-llm-v1
```

真实：

```env
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.example.com/v1
LLM_MODEL=your-model-name
LLM_API_KEY=
LLM_TIMEOUT_SECONDS=20
```

真实 Provider 缺少任一必需配置时，应用构建立即失败，不会伪造成功。

## 6. 执行轨迹

每类 Agent 运行可产生 `AgentExecutionTrace`：

- trace_id、workflow_id、user_id、agent_name；
- 开始/结束时间、延迟；
- 输入/输出安全摘要；
- 状态、错误类型/信息、warnings；
- Mock/真实 LLM 标志；
- data_source；
- 工具调用列表及每个工具的输入摘要、输出摘要、耗时、状态、异常。

存储为 `InMemoryTraceStore`，默认最多 500 条，不持久化，不要求数据库迁移。
Tool 调用和 Agent 节点共享同一个 TraceRecorder 和 Trace 模型。

## 7. 错误降级

- LLM 超时/429/HTTP/网络/无效结构：Agent 安全回退。
- 工具参数非法、不存在、越权、超时、Repository 异常：Executor 返回失败，
  CatalogAgent 回退直接检索。
- 预算耗尽：后续工具调用返回 `tool_call_limit_exceeded`；已有成功结果可继续用。
- 库存缺失：明确 `found=false`，不可售。
- 用户不存在：明确 `found=false`，不编造画像。
- Trace 失败：日志 warning，主流程继续。
- Redis/数据库失败：沿用阶段四降级与结构化错误。

## 8. 外部依赖与网络

默认测试：

- 不访问真实 LLM。
- 不访问真实网络。
- 不要求真实 API Key。
- 不要求 Redis/PostgreSQL/外部向量库。
- 使用隔离临时 SQLite 测试真实适配器。

真实 Redis 测试仍可选，通过 `RUN_REDIS_INTEGRATION=1` 开启。

真实 LLM 未用真实 Key 做端到端调用；HTTP 协议通过 MockTransport 验证。因此不能声称
“真实模型质量/真实供应商兼容性已验收”。

## 9. 已知技术债与边界

- 真实 LLM 仅实现 OpenAI-compatible `/chat/completions`，未适配其他厂商专有协议。
- 没有真实模型集成测试、质量评估或 SLA。
- 没有 MCP、A2A、工具市场或跨进程工具注册。
- Trace 仅内存，重启丢失；没有分布式追踪/持久化。
- 工具执行以同步 Repository 为主；`asyncio.wait_for` 无法中断阻塞中的同步 DB 调用。
- 基础脱敏和参数校验不等于完整 Prompt Injection/内容安全防御。
- 工具 allowlist 当前为静态配置，没有 RBAC/审批流。
- 没有真实 API Key 的 CI 集成测试；真实 Provider 的端到端网络调用未验证。

## 10. 文档与兼容性

- README 更新了阶段 4.5 能力、配置、接口、测试和边界。
- 新增阶段 4.5 架构与验收文档。
- 阶段四架构和验收文档增加 4.5 增量说明。
- 原有 API、LangGraph 拓扑、RAG、Redis、画像持久化未删除或重命名。
- `AgentResult` 只新增可选 `trace_id`；工作流响应只新增 `trace_ids`。

## 11. 最终声明

阶段 4.5 实现的是项目内的 OpenAI-compatible Tool Calling 协议层，不是 MCP，也不是
完整安全平台。工具结果来自真实 Repository/Service，LLM 不能伪造商品、库存或画像
事实；最终推荐排序仍由规则控制。默认测试完全离线，真实 LLM 网络调用未被声称已验证。
