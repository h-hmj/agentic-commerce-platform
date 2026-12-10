# Streamlit 演示前端

这是 `agentic-commerce-platform` 的轻量演示前端，不是生产电商后台。

## 边界

- 只通过 HTTP 调用 FastAPI。
- 不导入后端 Agent、Repository、数据库、ToolExecutor 或 LLM。
- 不复制商品/库存/画像数据。
- 不实现真实支付、订单、物流、登录或生产权限。
- 默认 Mock LLM、演示数据、无真实 API Key。
- Trace/MCP 信息来自后端，不由前端伪造。

## 安装

在后端依赖基础上安装 frontend extra：

```powershell
.\.venv\Scripts\python.exe -m pip install --no-build-isolation -e ".[dev,frontend]"
```

如果当前环境已经安装 Streamlit，也可以直接使用已有环境。

## 启动

终端 1：

```powershell
.\.venv\Scripts\python.exe -m uvicorn agentic_commerce_platform.api.app:app `
  --host 127.0.0.1 --port 8012
```

终端 2：

```powershell
.\.venv\Scripts\python.exe -m streamlit run frontend/streamlit_app.py `
  --server.port 8501
```

浏览器：

```text
http://127.0.0.1:8501
```

## 配置

侧边栏可以修改 API Base URL；环境变量默认值：

```env
FRONTEND_API_BASE_URL=http://127.0.0.1:8012
FRONTEND_TIMEOUT_SECONDS=30
FRONTEND_DEBUG=false
```

不要在浏览器/Streamlit 状态中保存 API Key。前端不读取或展示凭证。

## 演示场景

### 普通推荐

1. user_id = `u-demo-001`
2. 购物需求 = `适合学习的 Python 书籍`
3. 点击“开始推荐”
4. 查看工作流、商品、规则解释、风险、Trace、MCP 信息

### HITL 批准/拒绝

1. 打开“HITL 演示：强制高风险营销文案”
2. 点击“开始推荐”
3. 后端进入 `pending_approval`
4. 点击“批准并恢复”或“拒绝并结束”
5. 前端调用 approve/reject，再调用 workflow resume
6. 查看最终状态和新增 Trace

这个复选框只发送 `demo_high_risk=true`，触发后端真实的审批图/interrupt；
它不是真实广告发布。

### MCP 信息

页面调用 `GET /api/v1/mcp/info` 展示后端 ToolRegistry 中的三个工具和 Schema。
页面不直接执行 MCP；MCP 由独立 FastMCP Server 执行。MCP stdio 不在本页面伪造调用。

### 故障/降级

- API 未启动：显示连接错误，不显示推荐成功。
- 422/403/404/409/500：显示状态码和错误码。
- `partial_success`/`failed`/`degraded`：显示 warning、errors、data_source。
- 空商品：显示空列表提示。
- Trace 404：单条 trace 警告，不伪造。
- 长文本会截断；敏感 key 会 redact。

## 测试

```powershell
.\.venv\Scripts\python.exe -m pytest tests/frontend -q
```

测试覆盖 API Client、超时、连接失败、HTTP 错误、审批/恢复调用、Trace、脱敏和截断。

## 限制

- 没有登录/权限系统。
- 没有真实支付、订单、物流。
- 没有持久化审批或 Trace 管理。
- 价格输入当前不会传给 workflow API，因为后端 workflow 请求契约不包含价格过滤。
- 页面不是生产级后台，也不代表生产级安全和可观测性平台。
