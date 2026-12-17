# React 演示前端

## 1. 定位

`frontend/` 是 React + TypeScript + Vite 演示控制台：

- 展示商品推荐、画像、解释、风险、Trace 和 MCP 元数据。
- 展示 HITL pending/approve/reject/resume。
- 通过 HTTP 调用 FastAPI。
- 不实现真实支付、订单、物流、登录或生产权限。
- 默认 Mock、内存数据、无外部网络、无真实 API Key。

> 早期演示前端使用 Streamlit，当前项目已迁移至 React + TypeScript + Vite。

## 2. 前后端边界

```text
React / Vite
  → fetch HTTP
  → FastAPI /api/v1/*
  → backend services/agents/repositories
```

前端禁止：

- import Python Agent/Repository/LLM/ToolExecutor。
- 直接访问 SQLite/Redis。
- 复制商品、库存、画像数据。
- 伪造 MCP 调用或审批状态。

## 3. 目录

```text
frontend/
  package.json
  package-lock.json
  tsconfig.json
  vite.config.ts
  vitest.config.ts
  index.html
  .env.example
  src/
    main.tsx
    App.tsx
    api/
      client.ts
      types.ts
    pages/
      Dashboard.tsx
    components/
      HealthPanel.tsx
      RequestForm.tsx
      WorkflowStatus.tsx
      UserProfilePanel.tsx
      ProductList.tsx
      ProductCard.tsx
      ExplanationPanel.tsx
      RiskPanel.tsx
      TracePanel.tsx
      ApprovalPanel.tsx
      McpPanel.tsx
      ErrorAlert.tsx
      Badge.tsx
    format.ts
    styles/globals.css
```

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
POST /api/v1/conversations
POST /api/v1/conversations/{conversation_id}/messages
GET  /api/v1/conversations/{conversation_id}
```

`GET /api/v1/mcp/info` 是阶段八只读元数据接口，不执行 MCP 工具。前端展示工具
名称、Schema、capability、data_scope 和 read_only，不把 HTTP 调用描述为 MCP 调用。
MCP 面板还会从本轮 Trace 的 `tool_calls` 汇总“本轮调用次数”；这是内部 Tool Calling
统计，不是 MCP 协议调用次数。实际调用详情以“执行轨迹与工具调用”为准。

`context.demo_high_risk=true` 是显式演示开关：后端把营销文案标记为非合规，随后
走真实审批图和 interrupt/resume。默认 false。

## 5. CORS 和开发代理

后端配置：

```env
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173
```

- 不使用 `*`。
- 默认只允许本地 Vite 两个 origin。
- 生产环境需要显式配置部署 origin。

前端开发代理：

```ts
// vite.config.ts
"/api" -> http://127.0.0.1:8012
"/health" -> http://127.0.0.1:8012
```

`VITE_API_BASE_URL` 留空时使用同源相对路径 + Vite proxy；单独部署时设置为 FastAPI
地址，并确保 CORS 允许该前端 origin。

## 6. 启动

### 6.1 完整 Docker Compose（推荐演示）

```powershell
docker compose up -d --build
```

访问：

```text
http://localhost:5174
```

容器内 Nginx 会把 `/api` 和 `/health` 代理到 `api:8000`，前端的 API 调用地址不需要改成容器名。

### 6.2 本地开发

后端：

```powershell
.\.venv\Scripts\python.exe -m uvicorn agentic_commerce_platform.api.app:app `
  --host 127.0.0.1 --port 8012
```

前端：

```powershell
cd frontend
npm install
npm run dev
```

访问：

```text
http://localhost:5173
```

## 7. 页面功能

- 顶部：项目名、环境、API、LLM、MCP、HITL 状态。
- 左侧：user_id、query、category、价格输入、num_items、HITL 演示开关、开始/清空。
- 系统健康、用户画像、工作流摘要；健康面板同时显示向量存储是本地还是 Qdrant。
- 商品卡片与规则解释；展示检索来源和检索分数。
- 商品营销文案面板：展示文案、风格、合规状态、警告和来源，并明确它是营销文案而不是推荐解释。
- 勾选 2–3 件商品后并排对比价格、库存、类目、标签、解释和检索分数。
- 最近 5 条推荐历史保存在当前浏览器，只存摘要和 workflow 编号，可重新从后端恢复。
- 多轮会话：会话由后端进程内存维护，优先由 LLM 输出结构化意图（query/cheaper/
  max_price/min_price/clear_price/in_stock/rerun），非法 JSON 或模型失败时回退到
  现有规则解析；助手消息显示意图与来源（LLM 解析 / 规则兜底）。
- 空结果时调用真实 `POST /api/v1/catalog/search` 展示“目录中的其他商品”，
  并明确标注不是本次工作流推荐结果；类目和价格范围会用于这次兜底浏览。
- 风险评估。
- HITL 审批面板。
- Trace / Tool Calling 折叠面板。
- MCP 元数据面板。

价格输入会作为 `context.min_price` / `context.max_price` 传给 workflow；catalog 节点
使用它们过滤候选商品。空结果时，同一组价格和类目也会用于 `catalog/search` 兜底浏览。
如果只填一边价格，则只应用单边约束。

## 8. 普通推荐

1. 后端 8012，前端 5173。
2. user_id=`u-demo-001`，query=`适合学习的 Python 书籍`。
3. 点击开始推荐。
4. 查看商品、解释、风险、Trace 和 MCP 元数据。

## 9. HITL

1. 勾选“HITL 演示：强制高风险营销文案”。
2. 开始推荐，后端返回 `pending_approval`。
3. 批准：调用 approve，再调用 workflow resume。
4. 拒绝：调用 reject，再调用 workflow resume；保留中间商品，状态 rejected。
5. 审批状态以服务端返回为准。

## 10. 错误和降级

API Client 统一处理：

- 网络失败、超时。
- 422/403/404/409/500。
- 非 JSON。
- 保留 `error.code`、`message`、`details`。
- 不自动无限重试。

页面显示 `partial_success`、`failed`、`degraded`、warnings、errors、空商品和
trace 读取失败；不把降级显示成完整成功。

## 11. 测试

```powershell
cd frontend
npm run lint
npm run test
npm run build
```

实际结果：27 passed（Vitest + React Testing Library）。测试覆盖 API Client、
HTTP 错误、网络/超时、approve/reject/resume、Trace 脱敏、长文本截断、
商品/风险/MCP/审批组件、loading 防重复提交。

## 12. 边界

- 没有登录、RBAC、多租户。
- 没有真实订单/支付/物流。
- 不做 MCP Client；MCP 信息来自后端元数据。
- 审批/Trace 是后端内存状态。
- 不是生产级电商后台或安全/可观测性平台。
