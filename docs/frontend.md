# Streamlit 前端文档

## 1. 定位

`frontend/streamlit_app.py` 是面试和本地演示前端：

- 展示推荐工作流、画像、解释、风险、Trace 和 MCP 元数据。
- 展示 HITL pending/approve/reject/resume。
- 通过 FastAPI HTTP API 调用后端。
- 不实现真实支付、订单、物流、登录或生产权限。
- 默认 Mock、内存数据、无外部网络、无真实 API Key。

## 2. 目录

```text
frontend/
  __init__.py
  streamlit_app.py    页面入口
  api_client.py       HTTP-only 客户端
  models.py           ApiError 和敏感 key 集合
  ui_components.py    页面渲染/格式化
  README.md
```

## 3. 前后端边界

```text
Streamlit
  → httpx
  → FastAPI /api/v1/*
  → backend services/agents/repositories
```

前端禁止：

- import 后端 Agent/Repository/LLM/ToolExecutor。
- 直接访问 SQLite/Redis。
- 复制商品、库存、画像数据。
- 伪造 MCP 调用或审批状态。

## 4. 使用的 API

```text
GET  /health
GET  /api/v1/mcp/info
POST /api/v1/workflow/recommend
GET  /api/v1/users/{user_id}/profile
GET  /api/v1/traces/{trace_id}
GET  /api/v1/approvals/{approval_id}
POST /api/v1/approvals/{approval_id}/approve
POST /api/v1/approvals/{approval_id}/reject
GET  /api/v1/workflows/{workflow_id}
POST /api/v1/workflows/{workflow_id}/resume
```

`GET /api/v1/mcp/info` 是阶段八为演示前端增加的最小只读元数据端点，不修改旧的
MCP、HITL 或 workflow 语义。它只返回 ToolRegistry 中 mcp_client 可见的工具名称、
描述、Schema、capability、data_scope 和 read_only。

`context.demo_high_risk=true` 是显式演示开关，只在 HITL 演示时把营销文案标记为
非合规，随后仍走真实审批图和真实 interrupt/resume；默认 false，不影响普通请求。

## 5. 页面结构

- 左侧栏：API Base URL、user_id、query、category、价格输入、num_items、
  HITL 演示开关、开始推荐、清空结果。
- 系统状态：API、LLM、MCP、HITL、Redis、Trace。
- 用户画像。
- 工作流摘要。
- 推荐商品和规则解释。
- 风险评估。
- HITL 审批。
- Trace / Tool Calling。
- MCP 元数据。

价格输入当前仅展示，不传给 workflow API；后端 workflow 请求契约没有价格字段。

## 6. HITL 演示

1. 勾选“HITL 演示：强制高风险营销文案”。
2. 开始推荐。
3. 后端创建真实 pending approval，并暂停真实 LangGraph checkpoint。
4. 点击批准：
   - `POST /approvals/{id}/approve`
   - `POST /workflows/{id}/resume`
5. 点击拒绝：
   - `POST /approvals/{id}/reject`
   - `POST /workflows/{id}/resume`
6. 页面展示最终状态、保留商品和新增 Trace。

审批状态由后端 ApprovalStore 控制，前端不能直接改。

## 7. MCP 展示

前端展示 `GET /api/v1/mcp/info` 返回的元数据：

- MCP enabled/transport/user_id。
- 三个工具和 Schema 摘要。
- capability、data_scope、read_only。

前端**不直接执行 MCP**。MCP 工具由独立 FastMCP Server 执行；stdio/HTTP 启动方式
见 [MCP 文档](mcp.md)。页面不会把普通 HTTP API 调用描述为 MCP 调用。

## 8. 错误和降级

`ApiClient` 统一处理：

- 连接失败、超时。
- 422/403/404/409/500。
- 非 JSON/非对象响应。
- 后端 `error.code` 和友好中文消息。
- 不自动无限重试；用户可重新点击。

页面区分：

- `success`/`partial_success`/`failed`。
- `degraded=true`。
- 空 products。
- pending/approved/rejected/expired。
- Trace 不存在。

前端不显示完整堆栈；debug 折叠信息也会脱敏。

## 9. 测试

```powershell
.\.venv\Scripts\python.exe -m pytest tests/frontend -q
```

测试 API Client 正常请求、超时、连接失败、HTTP 错误、审批/恢复请求、Trace/MCP 路径、
脱敏、截断和缺失字段防御。

手工验收：

1. 启动 API 8012。
2. 启动 Streamlit 8501。
3. 普通 query 推荐。
4. 勾选 HITL demo，批准和拒绝各一次。
5. 查看 Trace 和 MCP 元数据。
6. 停止 API，刷新页面确认错误提示。
7. 确认页面无 API Key/Authorization/Token 展示。

## 10. 已知限制

- 没有自定义设计系统/响应式生产 UI。
- 没有登录、RBAC、多租户。
- 没有真实订单/支付/物流。
- MCP 调用不在 Streamlit 内直接执行。
- 审批/Trace 是后端内存状态。
- 价格筛选未接入 workflow API。
- 不是生产级后台或安全平台。
