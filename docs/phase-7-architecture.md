# 阶段七：最终工程化与交付架构

## 1. 阶段目标

阶段七不引入新业务能力，重点是把阶段一至阶段六整理成可安装、可演示、可测试、
可解释和可面试讲解的完整项目：

- 从零安装。
- 离线 Mock 演示。
- 统一 Demo。
- 本地性能/并发 smoke check。
- Docker 静态/运行说明。
- 最终架构、API、MCP、HITL 文档。
- 安全检查和技术债说明。

## 2. 交付结构

```text
FastAPI API
  ├─ phase-one skeleton /recommend
  ├─ workflow /workflow/recommend
  ├─ catalog / retrieval / users / traces
  ├─ approvals / workflows resume
  └─ health

Standalone MCP
  ├─ FastMCP stdio
  ├─ optional streamable HTTP /mcp
  └─ search_catalog / check_inventory / get_user_profile

Offline Demo
  └─ python -m agentic_commerce_platform.demo

Local benchmarks
  └─ python -m agentic_commerce_platform.benchmarks.run

Evaluation
  └─ python -m agentic_commerce_platform.evaluation.run

React demo frontend (phase 8)
  └─ frontend/
     ├─ React + TypeScript + Vite
     ├─ Vite /api proxy
     └─ HTTP only → FastAPI API
```

## 3. 最终架构

总体架构、LangGraph、Tool Calling、RAG、画像/记忆、MCP、HITL、失败降级和 Trace 图见
[最终架构](architecture.md)。本文不重复维护第二套图，避免文档漂移。

## 4. Demo 设计

`src/agentic_commerce_platform/demo.py`：

- 显式 `Settings(_env_file=None, use_real_adapters=False, redis_enabled=False)`。
- 不依赖真实 LLM、Redis、网络或 Docker。
- 使用 `TestClient` 运行真实 FastAPI app。
- 使用真实 LangGraph 工作流。
- 只在 demo 进程内替换为“高风险营销文案 Agent”，用于触发 HITL。
- 不修改生产 Agent 或 API 语义。
- 展示 MCP FastMCP `list_tools` / `call_tool` 和 current_user 拒绝。
- 失败时打印明确错误并退出非零，不吞异常。

## 5. Benchmark 设计

`src/agentic_commerce_platform/benchmarks/run.py`：

- health、顺序 workflow、并发 workflow。
- MCP 并发调用。
- TraceStore 并发写。
- ApprovalStore 并发状态转换。
- 输出 requests/successes/failures/avg/P95/max/errors。
- 明确 `external_services=false` 和“不是生产 SLA”。
- 阈值只在测试中使用宽松 smoke 边界，不作为性能承诺。

## 6. 安装与离线依赖

安装文档：

- [开发环境安装](development-setup.md)
- README 安装段落
- `scripts/setup_dev.ps1`
- `scripts/preflight.ps1`
- `scripts/build_wheelhouse.ps1`
- `scripts/run_acceptance.ps1`

原则：

- `.venv` 不作为交付物。
- 先安装 `setuptools`/`wheel`，再执行 `--no-build-isolation`。
- 离线环境必须有同平台 wheelhouse。
- 没有 wheelhouse 时不声称离线安装成功。

## 7. 安全与质量

- 默认 Mock 离线。
- 不硬编码 Key。
- `.env` 已忽略。
- Trace 脱敏。
- MCP 不绕过 ToolRegistry/current_user。
- HITL 服务端状态机。
- API 错误统一 envelope。
- 不新增数据库迁移。
- 旧接口语义不变。

## 8. 文档地图

```text
README.md                  项目入口、22 项交付说明
docs/architecture.md       最终架构和 10 张 Mermaid 图
docs/api.md                API 契约
docs/mcp.md                MCP 使用
docs/hitl.md               HITL 流程
docs/frontend.md           React 前端
frontend/README.md         前端启动/边界
docs/vector-store.md       本地向量与 Qdrant
docs/development-setup.md  安装/离线
docs/phase-5-architecture.md
docs/phase-6-architecture.md
docs/phase-6-acceptance.md
docs/phase-7-architecture.md
docs/phase-7-acceptance.md
```

## 9. 明确未实现

- A2A、生产级 MCP 集群、RBAC、多租户。
- 持久化审批/ checkpoint / Trace。
- 真实支付、订单、物流。
- 完整 Prompt Injection 防御和专业风控。
- 生产级分布式部署、SLA、真实 LLM 质量评估。
- Docker 镜像已实际构建，API 容器已验证；MCP HTTP 宿主端口 ClientSession 仍受 502 影响。

## 10. 最终交付判断

代码层面具备完整演示条件；最终验收条件还取决于：

- 验收方按 README/wheelhouse 准备依赖。
- Docker 镜像和 API 容器已完成实际构建/启动验证；MCP HTTP 宿主端口映射仍需排查。
- 不把本地 Mock/benchmark 结果描述为生产能力。
