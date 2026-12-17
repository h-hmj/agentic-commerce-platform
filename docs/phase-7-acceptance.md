# 阶段七验收记录

> 验收日期：2026-12-09（Asia/Shanghai）
>
> 结论：阶段七的安装文档、统一 Demo、性能/并发 smoke check、最终架构文档和验收脚本
> 已完成。当前开发环境通过测试；完全离线的验收环境仍需要验收方提供同平台 wheelhouse。
> 本机 Docker daemon 可用；阶段七镜像构建/API 容器验证见第 11 节，阶段八 Qdrant 容器验证见第 8 节。

## 1. 环境准备

仓库不提交 `.venv`。压缩包中的旧 `.venv` 不可移植，必须删除，不能跨机器复制。

```powershell
Remove-Item -Recurse -Force .venv -ErrorAction SilentlyContinue
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv\Scripts\python.exe -m pip install --no-build-isolation -e ".[dev]"
```

离线环境必须在联网的同平台机器生成 wheelhouse：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_wheelhouse.ps1 -Output .\wheelhouse
```

复制项目和 `wheelhouse/` 后：

```powershell
.\.venv\Scripts\python.exe -m pip install --no-index --find-links .\wheelhouse setuptools wheel
.\.venv\Scripts\python.exe -m pip install --no-index --find-links .\wheelhouse --no-build-isolation -e ".[dev]"
```

环境检查：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\preflight.ps1
```

没有 wheelhouse 时不能声称离线安装成功。

## 2. 全量与回归

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

```text
350 passed, 1 skipped, 2 warnings in 19.27s
```

```powershell
.\.venv\Scripts\python.exe -m pytest tests/regression -q
```

```text
3 passed, 1 warning
```

真实 Redis 可选：

```powershell
$env:RUN_REDIS_INTEGRATION = "1"
.\.venv\Scripts\python.exe -m pytest -q
```

```text
351 passed, 2 warnings (with real Redis)
```

## 3. Ruff

```powershell
py -3.12 -m ruff check src tests migrations
```

```text
All checks passed!
```

## 4. 自动评估

```powershell
.\.venv\Scripts\python.exe -m agentic_commerce_platform.evaluation.run
```

```text
total=12 passed=12 failed=0
```

阶段五/六指标保留；评估仍是离线工程评估，不是线上 LLM 质量评估。

## 5. Demo

```powershell
.\.venv\Scripts\python.exe -m agentic_commerce_platform.demo
```

退出码 0。覆盖：

- health。
- phase-one skeleton。
- 五 Agent / LangGraph。
- RAG 检索。
- 用户画像和记忆。
- Tool Calling / Trace。
- 规则解释和风险。
- 高风险 HITL pending。
- 审批批准 + `Command(resume=...)`。
- 审批拒绝安全结束。
- MCP list_tools、search_catalog、current_user 拒绝。

Demo 使用 Mock、内存数据，不访问外部网络，不修改真实用户数据。

## 6. 性能/并发 smoke check

```powershell
.\.venv\Scripts\python.exe -m agentic_commerce_platform.benchmarks.run `
  --iterations 3 --concurrency 2
```

本机一次实际输出：

```text
health_check: requests=3 successes=3 failures=0 avg=3.27ms p95=6.03ms max=6.03ms
offline_workflow_sequential: requests=3 successes=3 failures=0 avg=26.03ms p95=40.34ms max=40.34ms
offline_workflow_concurrent: requests=3 successes=3 failures=0 avg=29.30ms p95=36.04ms max=36.04ms
mcp_search_catalog_concurrent: requests=3 successes=3 failures=0 avg=0.98ms p95=1.32ms max=1.32ms
trace_store_concurrent_write: requests=3 successes=3 failures=0 avg=1.03ms p95=1.03ms max=1.03ms
approval_concurrent_transition: requests=2 successes=1 failures=1
```

`approval_concurrent_transition` 的 1 failure 是预期并发冲突，不是系统失败。
这些是本机 Mock 进程基准，**不是生产性能、吞吐或 SLA**。

测试：

```text
tests/integration/test_phase7_performance.py
```

覆盖 health、顺序/并发 workflow、MCP 并发、TraceStore 并发、ApprovalStore 并发、
慢 Tool 超时、benchmark 输出。

## 7. React 前端

阶段八新增 `frontend/`（React + TypeScript + Vite）：

- 通过 HTTP 调用 FastAPI，不导入后端 Agent/Repository/数据库。
- 普通推荐、画像、解释、风险、Trace、MCP 元数据。
- HITL 使用 `context.demo_high_risk=true` 触发真实审批图，页面调用 approve/reject
  后调用 workflow resume。
- Vite 开发代理 `/api` 和 `/health` 到 8012。
- 后端 CORS 默认只允许 localhost/127.0.0.1:5173，不使用 `*`。
- 前端测试：27 passed（Vitest + React Testing Library）。
- 多轮会话：首次需求、价格追问、会话历史和真实工作流复用；LLM 结构化意图解析，
  失败时回退规则解析，响应展示 `intent_source`。
- LLM 意图解析只输出会话上下文更新，不生成商品/库存/价格事实。
- 商品营销文案面板：文案、风格、合规状态和来源展示。
- 手工浏览器验收：普通推荐、HITL pending、批准恢复、拒绝结束、商品对比、历史恢复。
- 早期 Streamlit 前端已删除。

MCP 展示使用新增只读 `GET /api/v1/mcp/info`，不执行 MCP 工具，不伪造 MCP 调用。

## 8. Qdrant 向量存储

阶段八新增 `QdrantVectorStore` 适配现有 `VectorStore` 协议：

- `VECTOR_STORE_TYPE=local` 保持原有 SQLite/内存行为。
- `VECTOR_STORE_TYPE=qdrant` 使用 Qdrant collection。
- 商品 `product_id` 通过确定性 UUID 映射为 Qdrant point id，真实 ID 保存在 payload。
- 新增 `/health` 的 `vector_store_type` 字段，不主动探测 Qdrant 连接。
- `docker-compose.qdrant.yml` 提供 Qdrant 服务编排。
- 使用 `qdrant-client` 内存模式验证 upsert/search/delete/count、阈值和重复 upsert。
- 本机已通过 Docker Compose 启动 `qdrant/qdrant:latest`，容器状态 healthy；
  `products` collection 有 15 个 64 维向量；workflow 实际返回 3 个商品，
  检索来源为 vector。

## 9. API/MCP/HITL 验证

API 全部旧路径保留，新增审批/恢复路径与阶段六一致。

MCP 真实 stdio ClientSession：

```text
TOOLS ['search_catalog', 'check_inventory', 'get_user_profile']
IS_ERROR False
STRUCTURED_OK True
CROSS_USER_BLOCKED True
```

HITL 已验证：

- 低风险自动完成。
- 高风险 pending。
- 真实 interrupt。
- 批准后 resume。
- 拒绝后 rejected 且保留中间结果。
- 过期不能成功。
- 重复审批 409。
- 未授权 403。
- 不存在 404。

## 10. 安全检查

- 未发现真实 API Key、密码、Token 或 Cookie 硬编码。
- `.env.example` Key 为空。
- `.gitignore` 忽略 `.env`、`.venv`、`wheelhouse`、本地 DB。
- Trace 脱敏测试保留。
- MCP 不绕过 ToolRegistry/current_user。
- HITL 状态由服务端 Store 控制，resume 参数不能伪造批准。
- Demo 数据明确为内存 demo。
- 未修改旧 API 语义。
- `test_phase7_safety.py` 检查模板、Dockerfile、gitignore 和文档路径。

## 11. Docker

实际结果：

- Docker daemon：可用（Docker Desktop 29.9.2 / Engine 29.9.2）。
- 镜像构建：成功。
  ```text
  agentic-commerce-platform:phase7  372MB
  ```
- 修复了真实构建问题：`.dockerignore` 的 `.env.*` 曾排除 `.env.example`，导致
  `Dockerfile COPY .env.example` 失败；已加入 `!.env.example`。
- API 容器：启动成功，`/health` 返回 200；容器内 workflow 返回 success，
  approval 创建/批准成功。
- MCP streamable HTTP 容器：启动成功，容器内 `/mcp` initialize 返回 200；
  但通过 Docker Desktop 宿主机发布端口访问时返回 502，因此宿主 ClientSession
  仍未验证。
- MCP stdio：此前已在宿主机用真实 ClientSession 验证通过。

不能声称“MCP HTTP 宿主联调完成”；API 容器和镜像构建则已实际完成。

## 12. 文档

- `README.md`：项目入口、架构、安装、Demo、Benchmark、测试、限制、求职建议。
- `docs/architecture.md`：10 张实际 Mermaid 图。
- `docs/phase-7-architecture.md`：阶段七交付架构。
- `docs/phase-7-acceptance.md`：本文件。
- `docs/api.md`、`docs/mcp.md`、`docs/hitl.md`、`docs/development-setup.md`。

## 13. 未验证

- 完全离线且无 wheelhouse 的安装（必须准备 wheelhouse）。
- MCP streamable HTTP 宿主端口 ClientSession；容器内 initialize 已成功，stdio 已实测。
- Docker Desktop 宿主端口映射的 502 仍需进一步排查。
- 真实 LLM 质量/网络。
- 真实 PostgreSQL/MySQL。
- 生产 RBAC、持久化审批/checkpoint/Trace、分布式部署、SLA。

## 14. 交付判断

代码、当前环境测试、Demo、MCP stdio 和 HITL 具备演示和求职展示条件。
正式离线验收仍要求验收方准备 wheelhouse；Docker 需在 daemon 可用环境补验。
不得把当前状态描述为生产级部署、完整安全/风控平台或线上 LLM 质量评估。
