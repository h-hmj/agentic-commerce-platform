# agentic-commerce-platform

[![CI](https://github.com/h-hmj/agentic-commerce-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/h-hmj/agentic-commerce-platform/actions/workflows/ci.yml)

一个面向真实工程能力学习与求职展示的多 Agent 电商平台。当前仓库已经完成：

- **阶段一：工程骨架与基础设施**
- **阶段二：专业 Agent 的独立设计与实现**
- **阶段三：Supervisor、多 Agent 协作与 LangGraph 工作流**
- **阶段四：真实数据检索、RAG、用户画像持久化与记忆**
- **阶段 4.5：真实 LLM、Tool Calling 与 Agent 执行轨迹**
- **阶段五：Agent 安全、可靠性、自动评估与工程化**
- **阶段六：MCP 服务化、人机协同与可解释推荐**
- **阶段七：最终工程化、演示系统与项目交付**
- **阶段八：React + TypeScript + Vite 演示前端**

阶段三通过 **真实编译的 LangGraph StateGraph** 将五个专业 Agent 串成可执行流程，
并由 `SupervisorOrchestrator` 负责依赖注入、执行、错误降级和响应聚合。阶段四在
保持该拓扑不变的前提下加入 SQLite/SQLAlchemy 持久化、Redis/InMemory 记忆、确定性
本地 Embedding、向量检索和画像持久化。阶段 4.5 增加可配置的 OpenAI 兼容 Provider、
结构化工具注册/执行、CatalogAgent 工具调用和内存执行轨迹。阶段五增加基础
Prompt Injection 检测、工具 capability/用户范围、超时重试、失败预算、降级标记、
Trace 增强、离线评估和 Dockerfile。阶段六增加官方 MCP SDK 实现的只读 MCP Server、
真实 LangGraph 审批中断/恢复、内存 HITL 状态机、规则可解释推荐和结构化风险输出。

> **重要边界**
>
> - 默认 `USE_REAL_ADAPTERS=false`，测试使用 in-memory 适配器；打开后使用 SQLite。
> - SQLite 初始数据是明确标记的演示数据，不是真实生产商品/库存/用户数据。
> - 默认 `LLM_PROVIDER=mock`，保证离线运行；设置为 `openai_compatible` 并提供
>   `LLM_API_KEY`、`LLM_BASE_URL`、`LLM_MODEL` 后才调用真实 HTTP LLM。
> - `POST /api/v1/recommend` 仍保留阶段一 skeleton 行为，用于兼容。
> - 阶段三工作流接口是 `POST /api/v1/workflow/recommend`。
> - Redis 适配器已在本机真实 Redis 服务上验证（PING、key 前缀、TTL、行为/画像/
>   session 往返）。默认测试不依赖 Redis；真实集成测试通过
>   `RUN_REDIS_INTEGRATION=1` 显式开启。Redis 不可用时显式降级，不伪造写入成功。
> - 本地 RAG 使用确定性哈希 Embedding 和进程内/SQLite 向量索引，不是生产语义检索。
> - 内部 Tool Calling 与 MCP 是两层：MCP 是独立协议入口，内部 ToolExecutor 仍是唯一业务执行层。
> - MCP Server 是开发演示服务，不是生产 MCP 集群；默认关闭，需显式 `MCP_ENABLED=true`。
> - HITL 使用进程内存 ApprovalStore，重启丢失；不是持久化审批或 RBAC 平台。
> - 推荐解释是规则解释，不是 LLM 自由推理；风险提示不是专业风控模型。
> - 阶段五的 Prompt 风险检测只是可测试的基础防护，不是完整 Prompt Injection 防御。
> - 失败预算不是分布式熔断器；执行轨迹只存在进程内存，不是审计/可观测性平台。
> - 离线评估是工程正确性评估，不是真实 LLM 质量评估或在线评估平台。
> - Docker 镜像 `agentic-commerce-platform:phase7` 已实际构建，API 容器健康检查和工作流已验证；
>   MCP HTTP 容器可启动且容器内 initialize 成功，但本机宿主机端口映射返回 502，尚未完成
>   host ClientSession 联调。
> - 没有真实支付/订单/WMS、生产级 RBAC、A2A 或分布式部署。
> - MarketingAgent 只做基础敏感词检查，不声称完成完整广告法审查。
>
> 详细设计、数据优先级和未验证项见
> [阶段四架构](docs/phase-4-architecture.md)、
> [阶段 4.5 架构](docs/phase-4.5-architecture.md)、
> [阶段五架构](docs/phase-5-architecture.md) 与
> [阶段六架构](docs/phase-6-architecture.md)。

## 阶段目标

### 阶段一：工程骨架与基础设施

- 标准 Python src 项目、`pyproject.toml`、Pydantic v2 配置和领域模型。
- 项目级异常、统一日志、`BaseAgent`、`LLMProvider`、`MockLLMProvider`。
- FastAPI 健康检查与推荐骨架。
- 单元测试和 API 集成测试。

### 阶段二：专业 Agent

- `UserProfileAgent`
- `CatalogAgent`
- `RecommendationAgent`
- `InventoryAgent`
- `MarketingAgent`
- Repository Protocol、三个内存适配器、单 Agent Service 层。
- 规则画像、规则检索、规则排序、库存决策、营销文案和独立测试。

### 阶段三：多 Agent 协作

- 真实 LangGraph `StateGraph`、节点、条件边、编译图。
- Supervisor 显式注入五个 Agent、Repository、LLM、Settings、logger。
- 用户画像和商品目录并行，推荐节点等待两个分支汇聚。
- 推荐 → 库存 → 库存过滤 → 营销 → 聚合。
- 状态 reducer、AgentResult 保留、失败/空结果/全缺货处理。
- 新工作流 API 和端到端测试。

## 当前已实现

- Python 3.11+ / `src` 布局 / `pyproject.toml`。
- Pydantic v2 配置、领域模型、异常体系。
- 统一 console/JSON 日志、request_id/agent_name。
- `BaseAgent` 生命周期、超时、重试扩展点。
- 五个阶段二专业 Agent。
- 阶段三 LangGraph 工作流：
  - 8 个节点。
  - profile/catalog 并行。
  - 条件路由与安全失败路径。
  - Supervisor 依赖注入与图执行。
  - 最终响应聚合。
- 三个内存 Repository 和集中演示数据。
- 阶段四 SQLAlchemy 2.x 数据层：商品、库存、用户、行为、画像、向量表。
- Redis/InMemory 记忆适配器、确定性 Embedding、本地向量索引或 Qdrant，以及 RAG。
- 画像持久化、缓存、实时行为优先级与降级警告。
- 阶段 4.5：
  - `MockLLMProvider` 离线文本 + 可控 tool-call 协议。
  - `OpenAICompatibleLLMProvider` 真实 HTTP Provider。
  - `ToolRegistry`、`ToolExecutor`、工具权限、输入/输出 Schema、超时和调用预算。
  - `search_catalog`、`check_inventory`、`get_user_profile` 工具。
  - CatalogAgent 的 LLM 工具选择与安全降级。
  - 内存 Agent/工具执行轨迹和 `GET /api/v1/traces/{trace_id}`。
- 阶段五：
  - `InputSafetyChecker` 基础 Prompt 风险检测和安全工具阻断。
  - capability、data_scope、用户范围、危险参数格式和 Tool allowlist 校验。
  - LLM 有限重试/指数退避；只读 Tool 重试；Agent/Workflow 总超时。
  - 请求级失败预算和快速的降级状态。
  - Trace 增加 retry、security、degradation、error_code 事件。
  - 离线自动评估 `python -m agentic_commerce_platform.evaluation.run`。
  - 健康检查扩展和最小 Dockerfile。
- 阶段六：
  - 官方 `mcp>=1.16,<2.0` Python SDK 实现的 `search_catalog`、`check_inventory`、
    `get_user_profile` 只读 MCP 工具。
  - MCP stdio 默认 Transport；可选 streamable HTTP。
  - MCP 复用 ToolRegistry/ToolExecutor、capability、current_user scope、安全检查、
    Trace 和 Repository，不复制业务数据。
  - 真实 LangGraph `interrupt()` + `InMemorySaver` 的人工审批暂停/恢复。
  - 内存 ApprovalStore、审批状态机、审批 API 和 `/workflows/{id}/resume`。
  - 规则可解释推荐 `ProductExplanation` 和结构化 `RiskAssessment`。
  - 阶段六 Trace 事件、评估指标、配置、Docker/MCP/HITL 文档。
- 阶段七：
  - 从零安装、preflight、离线 wheelhouse 和统一验收脚本。
  - 一键离线 Demo：`python -m agentic_commerce_platform.demo`。
  - 本地 benchmark：`python -m agentic_commerce_platform.benchmarks.run`。
  - 最终架构图、Mermaid 流程图、API/MCP/HITL/安装/验收文档。
  - 轻量性能、并发、超时和失败预算 smoke check。
- 阶段八：
  - React + TypeScript + Vite 演示前端 `frontend/`。
  - 通过 HTTP API 展示推荐、解释、风险、Trace、MCP 元数据和 HITL。
  - 普通推荐、审批批准/拒绝、错误/降级、空结果和截断展示。
  - 空结果时通过真实 catalog API 提供目录兜底，并明确标注不是工作流推荐结果。
  - 支持 2–3 件商品并排对比、最近 5 条推荐历史，以及检索来源/检索分数展示。
  - 支持多轮会话：优先由 LLM 输出结构化意图，失败时回退规则解析；支持再便宜一点、预算调整、只看有货等追问。
  - 展示 MarketingAgent 生成的营销文案、风格、合规状态和来源。
  - 早期 Streamlit 前端已删除，不再作为最终前端。
- 阶段一 skeleton API 继续兼容。
- 全部测试通过；具体数量见 [阶段七验收](docs/phase-7-acceptance.md)。

## 阶段四快速开始

```bash
# 1. 创建环境并 bootstrap 构建工具（首次）
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv\Scripts\python.exe -m pip install --no-build-isolation -e ".[dev]"

# 2. 可选：复制配置并启用 SQLite 真实适配器
Copy-Item .env.example .env
# 编辑 .env: USE_REAL_ADAPTERS=true

# 3. 应用数据库迁移
.\.venv\Scripts\python.exe -m alembic upgrade head

# 4. 启动（必须使用虚拟环境解释器，避免全局 uvicorn）
.\.venv\Scripts\python.exe -m uvicorn agentic_commerce_platform.api.app:app --host 127.0.0.1 --port 8000 --reload
```

阶段四/4.5 新增接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| `POST` | `/api/v1/catalog/search` | 结构化 + 可选 RAG/工具商品搜索 |
| `POST` | `/api/v1/retrieval/search` | 返回 RAG 候选、分数、来源 |
| `GET` | `/api/v1/users/{user_id}/profile` | 读取/构建持久画像 |
| `POST` | `/api/v1/users/{user_id}/behaviors` | 写入行为事件 |
| `GET` | `/api/v1/traces/{trace_id}` | 读取内存执行轨迹；不存在返回 404 |
| `GET` | `/api/v1/mcp/info` | 前端展示的 MCP 工具元数据（不执行 MCP） |

离线默认模式不写数据库；`USE_REAL_ADAPTERS=true` 时使用
`data/agentic_commerce.db`（或 `DATABASE_URL`），并在数据库为空时按
`SEED_DEMO_DATA` 写入演示数据。

### 阶段 4.5 LLM 配置

默认离线：

```env
LLM_PROVIDER=mock
LLM_MODEL=mock-llm-v1
```

真实 OpenAI 兼容服务：

```env
LLM_PROVIDER=openai_compatible
LLM_BASE_URL=https://api.example.com/v1
LLM_MODEL=your-model-name
LLM_API_KEY=
LLM_TIMEOUT_SECONDS=20
```

缺少密钥、Base URL 或真实模型名时，Provider 构建立即返回明确配置错误，不会伪造调用。
当前测试使用 `httpx.MockTransport` 验证真实 Provider 的 HTTP 协议和错误映射，没有
默认访问真实 LLM。

## 阶段五运行

```powershell
# 安装开发依赖（首次先 bootstrap setuptools/wheel）
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv\Scripts\python.exe -m pip install --no-build-isolation -e ".[dev]"

# 完整离线测试
.\.venv\Scripts\python.exe -m pytest -q

# 离线评估（默认 Mock + 内存适配器）
.\.venv\Scripts\python.exe -m agentic_commerce_platform.evaluation.run

# 生成 Markdown 评估报告
.\.venv\Scripts\python.exe -m agentic_commerce_platform.evaluation.run `
  --format markdown --output docs/evaluation-report.md

# 启动服务
.\.venv\Scripts\python.exe -m uvicorn agentic_commerce_platform.api.app:app --host 127.0.0.1 --port 8012

# 健康检查
Invoke-RestMethod http://127.0.0.1:8012/health
```

Dockerfile 启动方式：

```powershell
docker build -t agentic-commerce-platform:phase7 .
docker run --rm -p 8000:8000 agentic-commerce-platform:phase7
```

默认镜像使用 `LLM_PROVIDER=mock`，不包含真实 API Key。当前已实际构建
`agentic-commerce-platform:phase7`（约 372MB），并启动 API 容器验证 `/health`、workflow
和审批；Docker daemon 可用。MCP HTTP 容器也已启动，但宿主机端口映射的 ClientSession
仍返回 502，不能声称 MCP HTTP 宿主联调完成。

### 完整 Docker Compose 一键启动

在根目录一条命令启动完整演示栈：

```powershell
docker compose up -d --build
```

会启动：

```text
api        FastAPI，宿主机 8000
frontend   React 构建产物 + Nginx，宿主机 5174
qdrant     向量库，宿主机 6333/6334
redis      短期记忆与缓存，容器内部 6379
```

访问：

```text
前端：http://localhost:5174
API：http://localhost:8000
Qdrant Dashboard：http://localhost:6333/dashboard
```

说明：

- 前端 Nginx 将 `/api` 和 `/health` 代理到 `api:8000`，浏览器不需要直连 API 或数据库。
- API 容器内固定使用 `USE_REAL_ADAPTERS=true`、`VECTOR_STORE_TYPE=qdrant`、
  `REDIS_ENABLED=true`，SQLite 数据持久化到 `api_data` 卷。
- Qdrant 数据使用 `qdrant_data` 卷，Redis 数据使用 `redis_data` 卷。
- 默认读取本机 `.env` 中的 `LLM_PROVIDER`/`LLM_API_KEY` 用于变量替换；没有 `.env` 时
  使用 Mock。需要强制离线演示时可以执行：

```powershell
$env:LLM_PROVIDER = "mock"
docker compose up -d --build
```

- 端口可通过 `API_PORT`、`FRONTEND_PORT`、`QDRANT_HTTP_PORT`、`QDRANT_GRPC_PORT` 覆盖。
- 独立 MCP Server 服务不包含在此 Compose 中，仍是可选的单独进程。
- 停止：

```powershell
docker compose down
```

- 如需清空持久化数据卷（会删除本地 SQLite/Qdrant/Redis 数据）：

```powershell
docker compose down -v
```

详细说明见 [Docker Compose 文档](docs/docker-compose.md)。

安全检查流程：

```text
用户查询/不可信商品文本
  → InputSafetyChecker
  → 高风险：禁止工具调用并记录 security event
  → 低风险：继续但记录 warning
  → ToolRegistry allowlist
  → ToolCallPolicy capability/data_scope
  → Pydantic 参数/输出校验
  → ToolExecutor
```

评估指标包括 `workflow_success_rate`、`valid_schema_rate`、
`inventory_constraint_pass_rate`、`unauthorized_tool_call_rate`、
`hallucinated_product_rate`、`fallback_correctness_rate`、
`trace_completeness_rate`、`sensitive_data_leak_rate`、`average_latency_ms`，
以及新增的 `retrieval_hit_rate`、`retrieval_source_match_rate`、
`price_constraint_pass_rate`、`product_count_accuracy_rate`、
`workflow_status_match_rate`、`tool_call_success_rate`。当前 12 个用例全部通过，
支持 `--format markdown` 输出可读报告。这是离线工程评估，不是在线 LLM 质量评估；
详见 [评估说明](docs/evaluation.md)。

## 阶段六 MCP 与 HITL 快速开始

```powershell
# MCP 默认关闭，先显式启用（本地 .env 或进程环境）
$env:MCP_ENABLED = "true"
$env:MCP_TRANSPORT = "stdio"
$env:MCP_USER_ID = "u-demo-001"

# 启动真实 MCP stdio Server（会等待 MCP Client 的 JSON-RPC）
.\.venv\Scripts\python.exe -m agentic_commerce_platform.mcp_server
```

MCP Client 配置示例、工具 Schema、HTTP Transport 和错误说明见
[MCP 使用文档](docs/mcp.md)。

HITL 审批 API：

```text
POST /api/v1/approvals
GET  /api/v1/approvals/{approval_id}
POST /api/v1/approvals/{approval_id}/approve
POST /api/v1/approvals/{approval_id}/reject
GET  /api/v1/workflows/{workflow_id}
POST /api/v1/workflows/{workflow_id}/resume
```

高风险营销文案会进入 `pending_approval`；审批后必须显式调用 resume。当前 ApprovalStore
是进程内存，重启丢失；它不是 RBAC 平台。详见
[HITL 审批流程](docs/hitl.md)。

Docker 镜像也包含 MCP Server（不自动启动）：

```powershell
docker build -t agentic-commerce-platform:phase6 .
# API
docker run --rm -p 8000:8000 agentic-commerce-platform:phase6
# MCP streamable HTTP（单独容器，默认仅本机绑定）
docker run --rm -p 8020:8020 -e MCP_ENABLED=true -e MCP_TRANSPORT=streamable-http `
  -e MCP_HOST=0.0.0.0 agentic-commerce-platform:phase6 `
  python -m agentic_commerce_platform.mcp_server
```

## 阶段三架构

```text
Client
  │ POST /api/v1/workflow/recommend
  ▼
WorkflowService
  │ 只委托 Supervisor，不编排 Agent
  ▼
SupervisorOrchestrator
  │ 注入 5 个 Agent + Repository bundle + 配置的 LLM Provider + Settings + logger
  │ 创建初始 state，执行编译后的 LangGraph
  ▼
initialize_request
  ├── user_profile ──┐
  └── catalog ───────┴──> recommendation
                              │
                              ├──> inventory → inventory_filter → marketing
                              │                        │
                              └────────────────────────┴──> aggregate → END
```

### Supervisor 职责

`SupervisorOrchestrator`：

1. 接收统一的 `RecommendationRequest`。
2. 创建带 request ID 的初始 `RecommendationWorkflowState`。
3. 用注入的五个 Agent 构建节点和 LangGraph。
4. 使用 `graph.astream(..., stream_mode="values")` 执行并保留最近成功快照。
5. 捕获图级未知异常，写入安全失败状态。
6. 聚合最终状态并转换为 `WorkflowRecommendationResponse`。

Supervisor 不实现任何业务规则，也不创建隐藏的全局 Agent。五个 Agent 均由应用工厂
显式创建并注入。

### LangGraph 节点

| 节点 | 职责 |
| --- | --- |
| `initialize_request` | 生成/确认 request_id、初始化时间、状态、结果集合 |
| `user_profile` | 调用 UserProfileAgent，失败时使用显式默认画像 |
| `catalog` | 根据 context 构造查询，调用 CatalogAgent |
| `recommendation` | 等待并行分支汇聚，调用 RecommendationAgent |
| `inventory` | 调用 InventoryAgent；失败时不得假设有货 |
| `inventory_filter` | 按推荐顺序过滤不可售商品 |
| `marketing` | 只对库存过滤后的商品生成文案 |
| `aggregate` | 计算总耗时、最终状态和商品数 |

节点通过 `Agent.run(request=...)` 调用 Agent，验证 `AgentResult.success` 和专用
Pydantic 输出模型；不直接相信字典，也不互相调用 Agent。

### 工作流状态

`RecommendationWorkflowState` 位于
`src/agentic_commerce_platform/orchestration/state.py`。

核心字段：

- 请求：`request_id`、`user_id`、`scene`、`num_items`、`context`
- 输入/中间结果：`user_profile_input`、`user_profile`、`catalog_input`、
  `candidate_products`、`recommendation_input`、`ranked_products`、
  `inventory_input`、`available_products`、`unavailable_products`、
  `inventory_alerts`、`marketing_input`、`marketing_copies`
- 可观测性：`agent_results`、`errors`、`warnings`、`current_node`、
  `workflow_status`、`failed_stage`、`started_at`、`completed_at`、
  `total_latency_ms`、`final_product_count`

并行字段使用 reducer：

- `agent_results`: 合并 profile/catalog 两个 AgentResult。
- `errors`: 按顺序去重合并。
- `warnings`: 按顺序去重合并。

其他状态字段只有一个写入者，避免并行覆盖。

### 并行执行

`initialize_request` 同时连接到 `user_profile` 和 `catalog`。两个节点在同一
LangGraph 并发 superstep 中运行，并且都连接到 `recommendation`，因此推荐节点会等待
两者完成。

未使用手工 `asyncio.gather`。并行由 LangGraph 图调度完成；测试使用两个带延迟的
注入 Agent 验证实际并发重叠。

### 数据流

```text
request.context → CatalogInput
user request → UserProfileInput
UserProfileOutput + candidate_products → RecommendationInput
RecommendationOutput.products → InventoryInput
InventoryOutput.available_products → 按 ranked order 过滤
filtered products → MarketingInput
marketing copies → final products only
所有 AgentResult/errors/warnings → aggregate → WorkflowRecommendationResponse
```

Agent 间没有直接调用，也没有全局通信；数据全部通过 LangGraph state 和显式节点输入
传递。

## 工作流响应

新增 `WorkflowRecommendationResponse`：

- `request_id`
- `user_id`
- `status`
- `workflow_status`
- `products`
- `marketing_copies`
- `unavailable_products`
- `inventory_alerts`
- `agent_results`
- `errors`
- `warnings`
- `total_latency_ms`
- `data_source=in_memory_demo`
- `llm_provider=mock`
- `messages`

`products` 是推荐结果经库存过滤后的顺序；缺货商品不会进入。Marketing copy 只能引用
最终 products。阶段一 `RecommendationResponse` 和 `/api/v1/recommend` 保持兼容。

## 错误和降级策略

| 失败 Agent | 安全降级 |
| --- | --- |
| UserProfileAgent | 显式默认画像，记录失败结果和 warning，继续推荐 |
| CatalogAgent | 候选为空，记录 error，跳过推荐，不伪造商品 |
| RecommendationAgent | ranked 为空，记录 error，不透传未排序候选 |
| InventoryAgent | available 为空，记录 error，跳过营销，不假设有货 |
| MarketingAgent | 保留商品和库存结果，文案为空，记录 error |
| 输出 Pydantic 校验失败 | 记录 `*_output_invalid`，不信任 AgentResult.data |
| 图级未知异常 | 通过 LangGraph 状态流保留最后成功快照的 `agent_results`/`errors`/`warnings`，追加 `workflow_execution_failed`，完整堆栈只进日志 |

状态区分：

- `success`：最终商品非空，无 errors/warnings。
- `partial_success`：有商品但存在失败/降级，或空目录/全缺货等可恢复空结果。
- `failed`：没有最终商品且存在明确错误，或图执行失败。

空商品列表和工具失败不会被混为一谈。

## 五个专业 Agent

| Agent | 职责 | 输入 | 输出 |
| --- | --- | --- | --- |
| `UserProfileAgent` | 规则分群、偏好、价格区间 | `UserProfileInput` | `UserProfileOutput` |
| `CatalogAgent` | 关键词/类目/价格筛选 | `CatalogInput` | `CatalogOutput` |
| `RecommendationAgent` | 规则排序与多样性 | `RecommendationInput` | `RecommendationOutput` |
| `InventoryAgent` | 可售性、低库存、限购 | `InventoryInput` | `InventoryOutput` |
| `MarketingAgent` | 安全营销文案 | `MarketingInput` | `MarketingOutput` |

阶段二规则保持原样：

- UserProfile 支持 `new_user`、`active`、`price_sensitive`、`high_value`、
  `churn_risk`；LLM 只解释，不提供画像事实。
- Recommendation 使用确定性规则：类目 +30、价格 +15、库存 +5、标签 +20，
  跨类目候选时每类目最多 2 个商品并应用多样性加成；单一类目候选按 `num_items` 取数。
- Inventory 将 `stock<=0` 和缺失库存视为不可售，低库存生成限购。
- Marketing 商品事实来自真实字段；LLM 只允许安全开场语白名单。

## API

启动时请使用当前虚拟环境的 Python，而不是直接调用可能来自全局 PATH 的 `uvicorn`：

```powershell
.\.venv\Scripts\python.exe -m uvicorn agentic_commerce_platform.api.app:app --host 127.0.0.1 --port 8000 --reload
```

激活虚拟环境后也可以：

```powershell
python -m uvicorn agentic_commerce_platform.api.app:app --host 127.0.0.1 --port 8000 --reload
```

如果直接运行 `uvicorn` 报：

```text
ModuleNotFoundError: No module named 'agentic_commerce_platform'
```

通常说明该命令解析到了全局 Python 的 `uvicorn.exe`。当前项目的 `.venv` 使用
`--system-site-packages` 时可能没有自己的 `uvicorn.exe`。使用上面的
`python -m uvicorn` 即可确保使用虚拟环境的解释器和已安装的 editable 包。

文档：<http://127.0.0.1:8000/docs>

阶段六审批/恢复接口：

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| POST | `/api/v1/approvals` | 创建 pending 审批，用于演示/集成 |
| GET | `/api/v1/approvals/{id}` | 查询审批；不存在 404 |
| POST | `/api/v1/approvals/{id}/approve` | 批准；重复 409，未授权 403 |
| POST | `/api/v1/approvals/{id}/reject` | 拒绝；不可再批准 |
| GET | `/api/v1/workflows/{id}` | 读取本进程最近工作流响应 |
| POST | `/api/v1/workflows/{id}/resume` | 恢复真实 LangGraph checkpoint |

### 阶段三工作流接口

```bash
curl -X POST http://127.0.0.1:8000/api/v1/workflow/recommend \
  -H "Content-Type: application/json" \
  -H "X-Request-ID: workflow-demo-1" \
  -d '{
    "user_id": "u-demo-001",
    "scene": "home",
    "num_items": 3,
    "context": {"keywords": ["python"], "locale": "zh-CN"}
  }'
```

响应示意（为简洁省略部分 `AgentResult` 的 `latency_ms`/`data` 字段）：

```json
{
  "request_id": "workflow-demo-1",
  "user_id": "u-demo-001",
  "status": "success",
  "workflow_status": "success",
  "products": [
    {
      "product_id": "p-001",
      "name": "Python 编程实战",
      "category": "books",
      "price": "89.00",
      "stock": 12,
      "tags": ["python", "programming", "backend"]
    }
  ],
  "marketing_copies": [
    {
      "product_id": "p-001",
      "copy": "精选books类目商品 Python 编程实战，售价 ¥89.00，适合注重品质体验的你。",
      "style": "premium",
      "compliance_passed": true,
      "warnings": [],
      "provider": "rule_based"
    }
  ],
  "unavailable_products": [],
  "inventory_alerts": [],
  "agent_results": {
    "user_profile_agent": {"agent_name": "user_profile_agent", "success": true},
    "catalog_agent": {"agent_name": "catalog_agent", "success": true},
    "recommendation_agent": {"agent_name": "recommendation_agent", "success": true},
    "inventory_agent": {"agent_name": "inventory_agent", "success": true},
    "marketing_agent": {"agent_name": "marketing_agent", "success": true}
  },
  "errors": [],
  "warnings": [],
  "total_latency_ms": 10.5,
  "data_source": "in_memory_demo",
  "retrieval_source": "in_memory_demo",
  "embedding_provider": "deterministic",
  "memory_source": null,
  "llm_provider": "mock",
  "messages": [
    "结果使用配置的数据适配器与 MockLLMProvider；不是真实线上推荐。"
  ]
}
```

### 阶段一兼容接口

- `GET /health` 继续工作。
- `POST /api/v1/recommend` 继续返回阶段一 `status=skeleton`、空 products。
- 原有阶段一 API 测试全部保留并通过。

## 当前 Mock 与内存数据的位置

| 位置 | 用途 |
| --- | --- |
| `MockLLMProvider` | 离线文本 + 可控协议级 tool calls，无网络 |
| `OpenAICompatibleLLMProvider` | 可配置真实 HTTP Provider；默认不启用 |
| `tools/` | 工具 Schema、注册表、权限、执行器和三个工具 |
| `infrastructure/observability/trace_*` | 内存执行轨迹与脱敏摘要 |
| `UserProfileAgent` | 规则画像 + LLM 解释 |
| `MarketingAgent` | 规则文案 + 可选 Mock 安全开场语 |
| `InMemoryCatalogRepository` | 固定演示商品 |
| `InMemoryInventoryRepository` | 固定演示库存 |
| `InMemoryUserBehaviorRepository` | 固定演示用户行为 |
| `infrastructure/data/demo_data.py` | 集中 phase-2 in-memory demo data |
| `infrastructure/database/` | SQLAlchemy 表、Repository、种子和迁移入口 |
| `infrastructure/cache/` | Redis/InMemory 记忆适配器 |
| `infrastructure/vector_store/` | 确定性 Embedding、本地向量索引和 Qdrant adapter |
| `infrastructure/security/checker.py` | 基础 Prompt 风险检测 |
| `tools/security.py` | capability、data_scope、失败预算 |
| `evaluation/` | 离线评估数据集、Runner 和 CLI |
| `mcp_server.py` | 官方 MCP SDK 的只读 stdio/HTTP Server |
| `infrastructure/approvals/` | 内存 ApprovalStore |
| `services/approval_service.py` | 审批状态和 Trace |
| `services/risk_service.py` | 规则风险输出 |
| `orchestration/graph.py` | 原图 + 可选 HITL interrupt 图 |
| `Dockerfile` / `.dockerignore` | 最小容器启动定义；未实际构建 |

默认离线模式返回 `data_source=in_memory_demo`；`USE_REAL_ADAPTERS=true` 时返回
`data_source=database`。RAG 和画像来源分别通过 `retrieval_source`、`memory_source`
和 `profile_source` 显式暴露。

## 当前未实现

- A2A、生产级 MCP 集群、OAuth/TLS/多租户 MCP。
- 持久化审批、审批通知/升级、生产级 RBAC、鉴权和限流。
- 完整 Prompt 管理、完整 Prompt Injection/内容安全防御、专业风控模型。
- Redis 集群/故障注入、PostgreSQL/MySQL 服务的集成测试与集群部署。
- 生产级向量数据库、语义 Embedding 模型和检索质量评估。
- 在线评估平台、真实 LLM 质量评估、SLA。
- HITL、Checkpoint 持久化、多轮完整对话管理。
- Prometheus/OpenTelemetry 平台、Kafka、真实订单/支付/WMS。
- 真实广告法审查、生产部署和前端。

## 目录结构

```text
agentic-commerce-platform/
├── README.md
├── pyproject.toml
├── .env.example
├── .gitignore
├── src/
│   └── agentic_commerce_platform/
│       ├── settings.py
│       ├── api/
│       │   ├── app.py
│       │   ├── dependencies.py
│       │   ├── exception_handlers.py
│       │   ├── middleware.py
│       │   └── routes/
│       │       ├── health.py
│       │       └── recommendation.py
│       ├── agents/
│       │   ├── base.py
│       │   ├── demo.py
│       │   ├── profile_agent.py
│       │   ├── catalog_agent.py
│       │   ├── recommendation_agent.py
│       │   ├── inventory_agent.py
│       │   └── marketing_agent.py
│       ├── domain/
│       │   ├── models.py
│       │   ├── agent_models.py
│       │   ├── enums.py
│       │   ├── errors.py
│       │   └── ports.py
│       ├── services/
│       │   ├── agent_runner.py
│       │   ├── recommendation_service.py
│       │   ├── product_recommendation_service.py
│       │   ├── profile_service.py
│       │   ├── catalog_service.py
│       │   ├── inventory_service.py
│       │   ├── marketing_service.py
│       │   └── workflow_service.py
│       ├── infrastructure/
│       │   ├── data/
│       │   │   ├── demo_data.py
│       │   │   ├── in_memory_catalog.py
│       │   │   ├── in_memory_inventory.py
│       │   │   └── in_memory_user_behavior.py
│       │   ├── llm/
│       │   │   ├── base.py
│       │   │   └── mock_provider.py
│       │   └── observability/
│       │       └── logging.py
│       └── orchestration/
│           ├── state.py
│           ├── nodes.py
│           ├── routing.py
│           ├── graph.py
│           ├── supervisor.py
│           ├── models.py
│           └── errors.py
├── tests/
│   ├── conftest.py
│   ├── helpers.py
│   ├── workflow_helpers.py
│   ├── unit/
│   │   ├── test_workflow_state.py
│   │   ├── test_workflow_nodes.py
│   │   ├── test_workflow_routing.py
│   │   ├── test_supervisor.py
│   │   └── ...阶段一/二测试
│   ├── integration/
│   │   ├── test_api.py
│   │   ├── test_langgraph_workflow.py
│   │   ├── test_end_to_end_recommendation.py
│   │   ├── test_workflow_failures.py
│   │   ├── test_workflow_observability.py
│   │   └── test_phase2_agent_flow.py
│   ├── regression/
│   │   ├── test_phase1_phase2_compatibility.py
│   │   └── test_phase3_compatibility_after_phase4.py
│   └── phase4_helpers.py
├── migrations/
│   ├── env.py
│   └── versions/0001_phase4_initial.py
└── docs/
    ├── architecture.md
    ├── phase-1-acceptance.md
    ├── phase-2-architecture.md
    ├── phase-3-architecture.md
    ├── phase-4-architecture.md
    └── phase-4-acceptance.md
```

## 安装

> **不要分发 `.venv`。** 虚拟环境包含本机绝对路径和平台二进制，必须在新机器上从
> `pyproject.toml` 重新创建。完整说明、离线 wheelhouse 方案和故障排查见
> [开发环境安装](docs/development-setup.md)。

Windows PowerShell（推荐显式使用 `.venv` 解释器）：

```powershell
cd multi-agent-ecommerce-platform
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv\Scripts\python.exe -m pip install --no-build-isolation -e ".[dev]"
```

为什么不能跳过第二步：`--no-build-isolation` 要求当前环境已存在
`setuptools`，而新建 Python 3.12 venv 默认不带 setuptools。缺少它时会出现：

```text
ModuleNotFoundError: No module named 'setuptools'
```

`pyproject.toml` 已在 `build-system.requires` 声明 `setuptools>=68` 和
`wheel>=0.42`，并在 `dev` extra 声明 `pytest`、`pytest-asyncio`、`ruff` 和
构建工具。没有网络时，需要按
[离线安装说明](docs/development-setup.md#4-离线安装)准备完整 wheelhouse；没有
wheelhouse 就不能离线安装，不能通过复制旧 `.venv` 解决。

POSIX：

```bash
cd multi-agent-ecommerce-platform
python3 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip setuptools wheel
./.venv/bin/python -m pip install --no-build-isolation -e ".[dev]"
```

也可以运行：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\setup_dev.ps1
# 离线：
powershell -ExecutionPolicy Bypass -File .\scripts\setup_dev.ps1 -Wheelhouse .\wheelhouse

# 检查环境是否完整
powershell -ExecutionPolicy Bypass -File .\scripts\preflight.ps1

# 跑完整验收命令（pytest/regression/ruff/evaluation）
powershell -ExecutionPolicy Bypass -File .\scripts\run_acceptance.ps1
```

如果验收方拿到的是包含 `.venv` 的压缩包：**先删除该 `.venv`**，不要尝试修复或复制
它；按上面的从零步骤创建。仓库本身不包含 `.venv`，也不应把 `.venv` 作为交付物。

离线环境必须在有网络的同平台机器生成完整 wheelhouse：

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\build_wheelhouse.ps1 -Output .\wheelhouse
```

生成后把项目目录和 `wheelhouse/` 一起复制到离线机器。缺少 wheelhouse 时不能离线安装；
不要伪造成功。

安装后必须用 `.venv` 的 Python 运行测试和 ruff；不要依赖系统 `python` 或全局
`uvicorn`。

## 环境变量

复制：

```powershell
Copy-Item .env.example .env
```

| 变量 | 默认值 | 说明 |
| --- | --- | --- |
| `APP_NAME` | `agentic-commerce-platform` | 应用名称 |
| `APP_VERSION` | `0.1.0` | 版本 |
| `APP_ENV` | `development` | 运行环境 |
| `DEBUG` | `false` | 生产必须为 false |
| `API_HOST` / `API_PORT` | `127.0.0.1` / `8000` | API 地址 |
| `LOG_LEVEL` / `LOG_FORMAT` | `INFO` / `console` | 日志 |
| `LLM_PROVIDER` | `mock` | `mock` 或 `openai_compatible` |
| `LLM_API_KEY` | 空 | 真实 Provider 必填；不记录、不写入仓库 |
| `LLM_BASE_URL` | 空 | 真实 Provider 必填，例如 `https://api.example.com/v1` |
| `LLM_MODEL` | `mock-llm-v1` | 真实 Provider 必须设置为真实模型名 |
| `LLM_TIMEOUT_SECONDS` | `20` | 单次真实 LLM 请求超时 |
| `LLM_MAX_RETRIES` | `1` | 可重试 LLM 失败的最大重试 |
| `LLM_BACKOFF_SECONDS` | `0.2` | 指数退避初始值 |
| `LLM_MAX_BACKOFF_SECONDS` | `2` | 最大退避 |
| `LLM_RETRY_ON_RATE_LIMIT` | `true` | 是否有限重试 429 |
| `TOOL_MAX_CALLS` | `2` | 每次 Agent 逻辑工具调用上限 |
| `TOOL_TIMEOUT_SECONDS` | `5` | 单次工具超时上限 |
| `TOOL_MAX_RETRIES` | `1` | 只读工具有限重试 |
| `AGENT_TIMEOUT_SECONDS` | `10` | Agent 执行超时 |
| `WORKFLOW_TIMEOUT_SECONDS` | `30` | LangGraph 工作流总超时 |
| `SECURITY_CHECK_ENABLED` | `true` | 基础 Prompt 风险检测 |
| `PROMPT_RISK_MODE` | `block` | 高风险始终禁止工具；低风险记录 warning |
| `TRACE_MAX_ITEMS` | `500` | 内存 Trace 上限 |
| `EVALUATION_ENABLED` | `true` | 离线评估能力开关 |
| `EVALUATION_DATASET_PATH` | `tests/fixtures/evaluation_cases.json` | 默认评估数据 |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | React 开发 origin；禁止 `*` |
| `MCP_ENABLED` | `false` | 是否启用独立 MCP Server；默认关闭 |
| `MCP_TRANSPORT` | `stdio` | `stdio` 或 `streamable-http` |
| `MCP_HOST` / `MCP_PORT` | `127.0.0.1` / `8020` | MCP HTTP 地址 |
| `MCP_USER_ID` | `u-demo-001` | MCP 当前演示用户范围 |
| `HITL_ENABLED` | `true` | 是否启用审批门 |
| `APPROVAL_TTL_SECONDS` | `1800` | 审批有效期 |
| `APPROVAL_STORE_TYPE` | `in_memory` | 当前仅内存 Store |
| `APPROVAL_REVIEWER_ID` | `demo-reviewer` | 演示审批人身份 |
| `EXPLANATION_ENABLED` | `true` | 规则解释开关 |
| `RISK_ASSESSMENT_ENABLED` | `true` | 风险输出开关 |

## 测试

```bash
python -m pytest -q
```

阶段三新增测试文件：

```text
tests/unit/test_workflow_state.py
tests/unit/test_workflow_nodes.py
tests/unit/test_workflow_routing.py
tests/unit/test_supervisor.py
tests/integration/test_langgraph_workflow.py
tests/integration/test_end_to_end_recommendation.py
tests/integration/test_workflow_failures.py
tests/integration/test_workflow_observability.py
tests/regression/test_phase1_phase2_compatibility.py
```

覆盖：

- 状态 reducer、初始字段、无敏感配置。
- 8 个节点独立执行。
- 条件路由：成功、空结果、失败、跳过营销。
- Supervisor 注入、完整执行、状态响应。
- 编译图节点/边。
- 并行实际重叠、并行失败结果保留。
- 各 Agent 失败、输出校验失败、未知图异常。
- 用户画像影响排序、显式状态数据流、库存过滤、文案对应。
- 工作流 API 成功、422、失败响应、无网络。
- 阶段一/二/三回归。
- 阶段四数据库、记忆、Embedding、RAG、画像持久化、API 和迁移测试。
- 阶段 4.5 LLM Provider、工具 Schema/权限/超时/预算、CatalogAgent 工具调用、
  Trace API、脱敏和失败隔离测试：
  - `tests/unit/test_llm_providers.py`
  - `tests/unit/test_tools.py`
  - `tests/unit/test_traces.py`
  - `tests/unit/test_catalog_tool_calling.py`
  - `tests/integration/test_phase45_api.py`
- 阶段五：
  - `tests/unit/test_phase5_security.py`
  - `tests/integration/test_phase5_evaluation.py`
  - `tests/unit/test_llm_providers.py`（重试/401/5xx 扩展）
  - `tests/unit/test_supervisor.py`（Workflow 超时）
  - `tests/fixtures/evaluation_cases.json`
- 阶段六：
  - `tests/integration/test_phase6_mcp.py`
  - `tests/integration/test_phase6_hitl.py`
  - `tests/integration/test_phase6_approval_api.py`
  - `tests/integration/test_phase6_explanations.py`
  - `tests/unit/test_phase6_approval_store.py`
  - 阶段五评估测试扩展阶段六指标
- 阶段七：
  - `tests/integration/test_phase7_performance.py`
  - `tests/integration/test_phase7_demo.py`
  - `tests/integration/test_phase7_safety.py`
- 阶段八：
  - `tests/integration/test_phase7_frontend.py`（后端契约与 CORS）
  - `frontend/src/api/client.test.ts`（Vitest）
  - `frontend/src/components/components.test.tsx`（Vitest）
  - `tests/integration/test_phase6_hitl.py`（demo_high_risk 前端演示开关）

当前实际结果：

```text
353 passed, 1 skipped, 2 warnings
```

warning 来自第三方 FastAPI/Starlette TestClient 对 httpx 的弃用提示，以及 Qdrant 测试中
客户端兼容性检查；不是项目测试失败。被跳过的 1 个测试是可选真实 Redis 集成测试。

本机已实际验证真实 Redis：

```powershell
$env:RUN_REDIS_INTEGRATION = "1"
.\.venv\Scripts\python.exe -m pytest -q
# 354 passed, 2 warnings
```

真实 LLM 测试不需要 API Key：新增测试使用 `httpx.MockTransport` 验证 HTTP 协议、
超时、限流、401/403 不重试、5xx 重试、无效响应和工具参数解析。默认套件不要求
Redis/PostgreSQL/外部向量库，不访问真实 LLM。

离线评估命令：

```powershell
.\.venv\Scripts\python.exe -m agentic_commerce_platform.evaluation.run
# total=12 passed=12 failed=0
```

## 阶段七最终交付

### 技术栈

- Python 3.12 / FastAPI / Pydantic v2 / SQLAlchemy 2 / Alembic。
- LangGraph 1.2 StateGraph + InMemorySaver checkpoint。
- 官方 Python MCP SDK 1.16（FastMCP）。
- OpenAI-compatible Provider + 默认 MockLLMProvider。
- SQLite、Redis（可选）、确定性本地 Embedding、内存/SQLite 向量索引。
- pytest / pytest-asyncio / ruff；内存 TraceStore 和 ApprovalStore。

### 核心流程入口

| 流程 | 代码/文档 |
| --- | --- |
| Tool Calling | `tools/executor.py` + `tools/registry.py`；[架构图](docs/architecture.md#4-tool-calling-流程) |
| RAG | `services/retrieval_service.py` + 本地向量索引；[架构图](docs/architecture.md#5-rag-检索流程) |
| 用户画像/记忆 | `services/profile_service.py` + `services/memory_service.py`；[架构图](docs/architecture.md#6-用户画像与记忆流程) |
| MCP | `mcp_server.py` + FastMCP；[MCP 文档](docs/mcp.md) |
| HITL | `orchestration/graph.py` + `approval_service.py`；[HITL 文档](docs/hitl.md) |
| 安全/降级/Trace | `infrastructure/security` + `trace_recorder.py`；[架构图](docs/architecture.md#9-失败降级与-trace) |

### 系统总体架构

```mermaid
flowchart TB
    C[Client / MCP Client] --> API[FastAPI :8000]
    C --> MCP[FastMCP stdio / :8020/mcp]
    API --> S[Application Services]
    MCP --> T[ToolRegistry + ToolExecutor]
    S --> SUP[Supervisor]
    SUP --> LG[LangGraph]
    LG --> A[5 Agents]
    A --> R[Repositories]
    T --> R
    R --> DB[InMemory / SQLite]
    R --> MEM[InMemory / Redis]
    R --> V[Local Vector Index]
    LG --> AP[InMemory ApprovalStore]
    API --> TR[TraceStore]
    MCP --> TR
    LG --> TR
```

### LangGraph 工作流

```mermaid
flowchart LR
    S([START]) --> I[initialize_request]
    I --> P[user_profile]
    I --> C[catalog]
    P --> R[recommendation]
    C --> R
    R -->|candidates| V[inventory]
    R -->|empty/failure| G[aggregate]
    V --> F[inventory_filter]
    F -->|available| M[marketing]
    F -->|empty/failure| G
    M --> G
    G --> E([END])
```

HITL 开启时为独立变体：`marketing → approval_gate → aggregate`。全部 10 张图见
[最终架构](docs/architecture.md)。

### 一键离线演示

```powershell
.\.venv\Scripts\python.exe -m agentic_commerce_platform.demo
```

演示 health、skeleton、五 Agent、RAG、画像/记忆、Tool Calling/Trace、解释/风险、
高风险 pending、批准 resume、拒绝路径、MCP list/call/current_user 拒绝。

默认 Mock、内存数据、无外部网络、无真实 Key，也不需要 Docker daemon。

### 本地性能检查

```powershell
.\.venv\Scripts\python.exe -m agentic_commerce_platform.benchmarks.run `
  --iterations 10 --concurrency 4
```

输出 health、顺序/并发 workflow、MCP 并发、TraceStore 并发、ApprovalStore 并发。
这是本机 smoke benchmark，**不是生产 SLA**。

### React + Vite 演示前端

```powershell
# 终端 1：后端
.\.venv\Scripts\python.exe -m uvicorn agentic_commerce_platform.api.app:app `
  --host 127.0.0.1 --port 8012

# 终端 2：前端
cd frontend
npm install
npm run dev
```

访问 `http://localhost:5173`。Vite 开发代理把 `/api` 和 `/health` 转发到 8012。
前端只通过 HTTP API 调用后端，不导入 Agent/Repository/数据库，不复制商品数据；
HITL 演示使用后端真实审批和 resume，MCP 工具信息来自后端
`GET /api/v1/mcp/info`，不伪造 MCP 调用。

前端验收：

```powershell
cd frontend
npm run lint
npm run test
npm run build
```

详见 [前端文档](docs/frontend.md) 和 [frontend/README.md](frontend/README.md)。

### CI

GitHub Actions 工作流位于 [`.github/workflows/ci.yml`](.github/workflows/ci.yml)，
在 `push`、`pull_request` 和手动触发时运行两个 job：

```text
backend
  - Python 3.12
  - 启动 Redis 7 服务
  - pytest（含真实 Redis 集成测试）
  - regression
  - ruff
  - docker compose config

frontend
  - Node 22
  - npm ci
  - npm run lint
  - npm run test
  - npm run build
```

CI 不需要 `.env`、真实 LLM Key 或 Docker；后端测试使用 Mock LLM 和 Qdrant 内存模式。

### 文档地图

- [最终架构与 10 张流程图](docs/architecture.md)
- [离线评估说明](docs/evaluation.md)
- [最新离线评估报告](docs/evaluation-report.md)
- [完整 Docker Compose](docs/docker-compose.md)
- [阶段七架构](docs/phase-7-architecture.md)
- [阶段七验收](docs/phase-7-acceptance.md)
- [API](docs/api.md)
- [React 前端](docs/frontend.md)
- [frontend/README](frontend/README.md)
- [向量存储：本地与 Qdrant](docs/vector-store.md)
- [MCP](docs/mcp.md)
- [HITL](docs/hitl.md)
- [安装/离线 wheelhouse](docs/development-setup.md)

### 求职展示建议

建议重点讲：

1. Supervisor + LangGraph 只做编排，业务规则留在 Agent。
2. LLM 工具选择与服务端 ToolExecutor/allowlist/权限的边界。
3. 真实 LangGraph interrupt/resume 的 HITL 状态机，而不是 sleep 轮询。
4. 规则解释如何避免 LLM 编造用户事实，以及风险/Trace 的可追溯性。
5. MCP 是协议入口而不是 A2A，以及内存状态/生产能力的边界。

## 设计决策

- LangGraph 使用原生 fan-out/fan-in，不手工 `asyncio.gather`。
- 状态 reducer 只用于并行写入字段，避免状态覆盖。
- Supervisor 只编排，不承载规则。
- 阶段一 `/recommend` 保留 skeleton，新增独立工作流 API，避免破坏兼容。
- 失败而不是空列表：错误写入 errors/warnings 和 agent_results，不能静默降级。
- 库存失败绝不默认有货。
- 营销文案只接受最终可售商品，响应再次校验。
- 相似度只作为 RAG 召回和规则排序的辅助信号，不替代 RecommendationAgent。
- Redis 故障显式降级并记录警告，不伪造缓存写入成功。
- Tool Calling 采用“LLM 选择工具、Executor 校验并执行、业务规则决定最终排序”的边界；
  LLM 不能直接写商品、库存或画像事实。
- 安全检查在服务端执行；高风险查询阻断工具，不依赖 Prompt 自律。
- 只读工具才允许有限重试；失败预算按请求隔离，不做跨用户全局熔断。
- 执行轨迹记录失败被隔离，不能改变主业务结果。
- 默认测试离线；真实 SQLite 使用隔离临时数据库。

## 后续阶段规划

1. **阶段九：生产可观测性**：OpenTelemetry、Prometheus、持久化 Trace 和告警。
2. **阶段十：生产部署**：鉴权、RBAC、限流、异步数据库、Redis/向量集群和分布式调度。
3. **后续扩展**：A2A、多租户审批、真实营销发布、HITL 通知和工作流持久化。

## 设计文档

- [阶段一架构说明](docs/architecture.md)
- [阶段一验收记录](docs/phase-1-acceptance.md)
- [阶段二架构说明](docs/phase-2-architecture.md)
- [阶段三架构说明](docs/phase-3-architecture.md)
- [阶段四架构说明](docs/phase-4-architecture.md)
- [阶段四验收记录](docs/phase-4-acceptance.md)
- [阶段 4.5 架构说明](docs/phase-4.5-architecture.md)
- [阶段 4.5 验收记录](docs/phase-4.5-acceptance.md)
- [阶段五架构说明](docs/phase-5-architecture.md)
- [阶段五验收记录](docs/phase-5-acceptance.md)
- [阶段六架构说明](docs/phase-6-architecture.md)
- [阶段六验收记录](docs/phase-6-acceptance.md)
- [阶段七架构说明](docs/phase-7-architecture.md)
- [阶段七验收记录](docs/phase-7-acceptance.md)
- [最终架构与流程图](docs/architecture.md)
- [MCP 使用文档](docs/mcp.md)
- [HITL 审批流程](docs/hitl.md)
- [API 文档](docs/api.md)
- [开发环境安装与离线依赖](docs/development-setup.md)
