# MCP Server 使用文档

## 1. 当前实现

- 使用官方 Python MCP SDK `mcp>=1.16,<2.0`（本机验证 1.16.0）。
- 服务入口：`agentic_commerce_platform.mcp_server`。
- 工具：`search_catalog`、`check_inventory`、`get_user_profile`。
- 默认 Transport：stdio。
- 可选 Transport：streamable HTTP。
- 默认 `MCP_ENABLED=false`，需显式开启。
- 只读工具；没有写入、支付、订单或发布工具。

MCP 工具复用：

```text
ToolRegistry → ToolCallPolicy → ToolExecutor → Repository / Service
```

它不会复制一套商品、库存或用户数据，也不会创建隐藏的全局 Repository/LLM。

## 2. stdio 启动

在项目根目录：

```powershell
$env:MCP_ENABLED = "true"
$env:MCP_TRANSPORT = "stdio"
$env:MCP_USER_ID = "u-demo-001"
.\.venv\Scripts\python.exe -m agentic_commerce_platform.mcp_server
```

stdio 进程会等待 MCP Client 发送 JSON-RPC，不是普通 HTTP 服务。日志写 stderr，
stdout 保留给 MCP 协议。

MCP Client 配置示例（路径替换为本机绝对路径）：

```json
{
  "mcpServers": {
    "agentic-commerce": {
      "command": "E:\\Documents\\deepseek-harness\\default-workspace\\multi-agent-ecommerce-platform\\.venv\\Scripts\\python.exe",
      "args": ["-m", "agentic_commerce_platform.mcp_server"],
      "env": {
        "MCP_ENABLED": "true",
        "MCP_TRANSPORT": "stdio",
        "MCP_USER_ID": "u-demo-001",
        "LLM_PROVIDER": "mock"
      }
    }
  }
}
```

## 3. streamable HTTP 启动

```powershell
$env:MCP_ENABLED = "true"
$env:MCP_TRANSPORT = "streamable-http"
$env:MCP_HOST = "127.0.0.1"
$env:MCP_PORT = "8020"
.\.venv\Scripts\python.exe -m agentic_commerce_platform.mcp_server
```

MCP 路径：`http://127.0.0.1:8020/mcp`。

这是开发演示绑定，不使用生产鉴权、TLS、限流或多副本。不要直接暴露到公网。
FastAPI 普通业务 API 仍在 8000 端口，MCP 协议入口与其分离。

## 4. 工具与 Schema

### search_catalog

输入：

```json
{
  "query": "python",
  "category": "books",
  "limit": 10,
  "in_stock_only": true
}
```

输出核心字段：

```json
{
  "success": true,
  "tool_name": "search_catalog",
  "request_id": "...",
  "trace_id": "...",
  "data": {
    "products": [],
    "matched_count": 0,
    "source": "in_memory_demo",
    "retrieval_source": "vector",
    "warnings": []
  },
  "data_source": "in_memory_demo",
  "warnings": [],
  "error_code": null
}
```

### check_inventory

输入：

```json
{"product_id": "p-001"}
```

输出 data 包含 `found`、`stock`、`source`、`warnings`。缺失库存返回 found=false，
不得当成有货。

### get_user_profile

输入：

```json
{"user_id": "u-demo-001"}
```

服务端当前用户来自 `MCP_USER_ID`。如果传入其他 user_id，返回
`tool_user_scope_denied`，不泄露其他用户是否存在。

## 5. 错误

错误使用 `MCPToolResponse` 的稳定字段，不返回堆栈、API Key、Prompt 或密码：

| error_code | 场景 |
| --- | --- |
| `security_blocked` | Prompt 风险检测阻断 |
| `tool_not_found` | 未注册工具 |
| `tool_permission_denied` | Tool allowlist 不允许 |
| `tool_capability_denied` | 缺少 capability |
| `tool_user_scope_denied` | 跨用户访问 |
| `tool_invalid_arguments` | Pydantic/参数校验失败 |
| `tool_timeout` | 工具超时 |
| `tool_execution_failed` | Repository 或工具异常 |
| `tool_failure_budget_exhausted` | 请求失败预算耗尽 |

MCP SDK 自身对未知工具/非法参数也可能返回协议级 ToolError；两种情况都不会泄露
内部堆栈。

## 6. 权限与安全

- MCP client 使用固定服务端 `mcp_client` 身份。
- 能力固定为 catalog:read、inventory:read、profile:read。
- 不接受客户端自报 capability 或 admin。
- `get_user_profile` 只读 `MCP_USER_ID`。
- search query 经过 `InputSafetyChecker`。
- 参数长度、limit、ID 格式由 Pydantic 校验。
- Trace 记录 MCP 请求和 tool_calls，密钥字段脱敏。
- MCP 工具没有文件、Shell、网络、数据库写入能力。

## 7. 测试与演示边界

- 默认测试不启动外部 MCP Client，不需要网络。
- 单元/集成测试直接使用 FastMCP 的 real tool registry/call path，验证 Schema、
  权限、安全、Trace。
- 本机已通过真实 stdio ClientSession 验证 `list_tools` 和 `call_tool`；该验证需要
  Windows 管道权限，普通 CI 可使用进程内 MCP 测试。
- 当前 MCP Server 是开发演示服务，不是生产 MCP 集群；不支持 OAuth、审计、
  tenant 隔离或水平扩展。

## 8. Docker

API 镜像同时包含 MCP Server，但默认不启动 MCP：

```powershell
docker build -t agentic-commerce-platform:phase6 .
```

stdio（前台交互）：

```powershell
docker run --rm -i -e MCP_ENABLED=true -e MCP_TRANSPORT=stdio `
  agentic-commerce-platform:phase6 python -m agentic_commerce_platform.mcp_server
```

streamable HTTP（单独容器）：

```powershell
docker run --rm -p 8020:8020 -e MCP_ENABLED=true -e MCP_TRANSPORT=streamable-http `
  -e MCP_HOST=0.0.0.0 agentic-commerce-platform:phase6 `
  python -m agentic_commerce_platform.mcp_server
```

未运行 Docker daemon 的机器不能声称已验证镜像构建或容器启动。
