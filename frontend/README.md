# React 演示前端

React + TypeScript + Vite 的 Agentic Commerce Platform 控制台。

> 早期演示前端使用 Streamlit，当前已迁移到 React + TypeScript + Vite。

## 边界

- 只通过 HTTP 调用 FastAPI。
- 不 import Python Agent、Repository、数据库、ToolExecutor 或 LLM。
- 不复制商品/库存/画像数据。
- 不实现真实支付、订单、物流、登录或生产 RBAC。
- 默认 Mock，不需要真实 API Key。
- MCP 工具信息来自后端 `/api/v1/mcp/info`；前端不伪造 MCP 调用。

## 安装

```powershell
cd frontend
npm install
```

## 启动

终端 1：

```powershell
.\.venv\Scripts\python.exe -m uvicorn agentic_commerce_platform.api.app:app `
  --host 127.0.0.1 --port 8012
```

终端 2：

```powershell
cd frontend
npm run dev
```

访问 `http://localhost:5173`。

## 配置

Vite 开发代理默认：

```text
/api    -> http://127.0.0.1:8012
/health -> http://127.0.0.1:8012
```

`frontend/.env.example`：

```env
VITE_API_BASE_URL=
VITE_API_TIMEOUT_MS=30000
VITE_DEV_API_TARGET=http://127.0.0.1:8012
```

`VITE_API_BASE_URL` 留空使用 Vite 代理；单独部署时设为 FastAPI origin。
后端 `.env` 的 `CORS_ORIGINS` 必须包含前端 origin，不能使用 `*`。

## 命令

```powershell
npm run lint
npm run test
npm run build
npm run preview
```

## 演示

1. 普通推荐：`u-demo-001`、`适合学习的 Python 书籍`。
2. 商品对比：勾选 2–3 件商品，查看并排对比表。
2.1 营销文案：查看 MarketingAgent 为每件商品生成的文案、风格和合规状态。
3. 推荐历史：完成推荐后从左侧“最近推荐”恢复摘要。
4. 多轮会话：先输入需求，再发送“再便宜一点”“预算 100”“只看有货的”。
5. 高风险 HITL：打开 HITL 演示开关，批准/拒绝后调用 resume。
6. Trace：展开 agent trace 和 tool_call。
7. MCP：查看后端返回的三个工具、Schema 和调用次数。
7. 空结果：输入 Java 书籍，页面会展示“目录中的其他商品”，并明确标注不是工作流推荐。
8. 故障：关闭后端后点击推荐，应显示连接错误，不显示成功。

## 限制

- 没有登录、RBAC、真实支付/订单/物流。
- 没有直接 MCP Client；只展示后端 MCP 元数据。
- 审批/Trace 是内存状态。
- 演示前端，不是生产后台。
