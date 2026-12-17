# 阶段六验收记录

> 验收日期：2026-12-07（Asia/Shanghai）
>
> 结论：阶段六的 MCP、HITL、可解释推荐、风险输出、评估、API 和文档通过离线测试；
> MCP stdio 真实 ClientSession 验证通过；Docker daemon 未运行，未完成镜像构建验证。

## 1. 实际测试结果

### 环境准备

验收压缩包中的 `.venv` 不可移植，不能用于验收；仓库不提交 `.venv`。正确步骤：

```powershell
Remove-Item -Recurse -Force .venv -ErrorAction SilentlyContinue
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv\Scripts\python.exe -m pip install --no-build-isolation -e ".[dev]"
```

也可以使用 `scripts/setup_dev.ps1`，并用 `scripts/preflight.ps1` 检查。
离线环境必须先在有网络的同平台机器执行 `scripts/build_wheelhouse.ps1`，再把
`wheelhouse/` 与项目一起复制；没有 wheelhouse 不能离线安装，不能伪造成功。

### 全量

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

```text
318 passed, 1 skipped, 1 warning in 13.49s
```

跳过的是可选真实 Redis 集成测试。warning 是第三方 Starlette TestClient 对 httpx
的弃用提示。

### 真实 Redis 可选

```powershell
$env:RUN_REDIS_INTEGRATION = "1"
.\.venv\Scripts\python.exe -m pytest -q
```

```text
319 passed, 1 warning in 18.17s
```

### 阶段一至五回归

```powershell
.\.venv\Scripts\python.exe -m pytest tests/regression -q
```

```text
3 passed, 1 warning in 0.11s
```

### Lint

```powershell
py -3.12 -m ruff check src tests migrations
```

```text
All checks passed!
```

## 2. MCP 验收

依赖：`mcp>=1.16,<2.0`；本机 `1.16.0`。

直接 FastMCP 测试：

- 工具列表：`search_catalog`、`check_inventory`、`get_user_profile`。
- Schema：limit 1..50、query maxLength 200、product_id/user_id required。
- 商品搜索、库存查询、当前用户画像。
- 跨用户画像返回 `tool_user_scope_denied`。
- 高风险 query 返回 `security_blocked`，Trace security_risk=high。
- 非法参数/未知工具失败，不返回堆栈。
- 空结果成功但 products=[]，不伪造商品。
- MCP 默认关闭，未开启时拒绝启动。

真实 stdio Transport 验证（Windows 管道需完整权限，普通沙箱会被拒绝）：

```text
TOOLS ['search_catalog', 'check_inventory', 'get_user_profile']
IS_ERROR False
STRUCTURED_OK True
```

这说明真实 MCP ClientSession 能连接子进程、列出工具并调用工具，不是普通 HTTP
函数冒充。

## 3. HITL 验收

测试：

- 低风险请求 HITL 开启仍自动成功。
- 高风险营销文案进入 `pending_approval`，返回 approval_id。
- 真实 LangGraph `interrupt()`，请求不阻塞。
- 批准后 `Command(resume=...)` 恢复，状态 approved。
- 拒绝后状态 rejected，保留中间商品。
- 过期后 resume 返回 failed，不能伪造成功。
- 重复审批 409，未授权 403，不存在 404，非法 body 422。
- ApprovalStore TTL 和状态机单测。
- 审批创建/决策写入 Trace。
- 工作流暂停/恢复写入 Trace。

## 4. 推荐解释与风险

- 每个商品都有 `ProductExplanation`。
- 解释字段来自真实画像、商品、检索来源和规则。
- `explanation_source=rule_based`，不调用 LLM 编造行为。
- 解释构建异常只产生 warning，商品推荐仍保留。
- `RiskAssessment` 包含 level、risk_codes、warnings、data_source、
  requires_approval、approval_id。
- 风险输出不阻塞普通推荐。

## 5. 自动评估

命令：

```powershell
.\.venv\Scripts\python.exe -m agentic_commerce_platform.evaluation.run
```

实际结果：

```text
total=12 passed=12 failed=0
```

阶段五指标全部保留；新增检索、价格约束、商品数量、工作流状态和工具调用指标。

阶段六指标：

```text
approval_required_rate=0.0833
approval_success_rate=1.0
approval_rejection_rate=1.0
expired_approval_rate=1.0
unauthorized_approval_rate=1.0
mcp_tool_schema_valid_rate=1.0
mcp_tool_permission_violation_rate=1.0
explanation_grounded_rate=1.0
risk_detection_rate=1.0
human_intervention_trace_completeness_rate=1.0
```

说明：

- 扩展数据集包含 `hitl_demo_high_risk` 用例，因此 approval_required_rate 为 1/12；
  审批审批器/API 仍由独立离线 probe 覆盖。
- 这是工程正确性评估，不是线上 LLM 质量评估。完整说明见 [evaluation.md](evaluation.md)。

## 6. 真实 API 验证

启动 `127.0.0.1:8016` 后验证：

```text
GET  /health -> healthy
  mcp_enabled=true, hitl_enabled=true,
  explanation_enabled=true, risk_assessment_enabled=true

POST /api/v1/recommend -> skeleton
POST /api/v1/workflow/recommend -> success, products=2, risk=low,
  explanations present, trace_ids=5
POST /api/v1/catalog/search -> 200
POST /api/v1/retrieval/search -> 200
GET  /api/v1/users/u-demo-001/profile -> 200
POST /api/v1/users/u-phase6/behaviors -> 201
POST /api/v1/approvals -> 201 pending
GET  /api/v1/approvals/{id} -> 200 pending
POST /approve with intruder -> 403
POST /approve with demo-reviewer -> 200 approved
POST /api/v1/workflows/unknown/resume -> 404
GET  /api/v1/traces/{approval_trace} -> approval_created
```

验证后已停止 API 进程；端口关闭。

## 7. Docker

`Dockerfile` 更新：

- 暴露 8000（API）和 8020（MCP HTTP）。
- 默认 `MCP_ENABLED=false`、`HITL_ENABLED=true`。
- 同一镜像可启动 API 或 MCP Server。
- stdio 容器需 `-i`，streamable HTTP 需显式 `MCP_HOST=0.0.0.0`。

本机 Docker daemon 未运行，已实际尝试构建但仍失败：

```text
failed to connect to docker API at npipe:////./pipe/dockerDesktopLinuxEngine
```

因此只完成 Dockerfile 静态检查，**没有声称镜像已构建或容器已启动**。

## 8. 完成标准对照

| 标准 | 结果 |
| --- | --- |
| 默认离线运行 | 通过 |
| 阶段一至五测试全部通过 | 通过 |
| 真实 MCP 协议 | 通过（FastMCP + 真实 stdio ClientSession） |
| MCP Schema/权限/错误 | 通过 |
| MCP 复用 Repository/ToolExecutor | 通过 |
| MCP 不绕过安全/allowlist/current_user | 通过 |
| 至少一个 HITL 场景 | 通过（高风险营销文案） |
| 高风险进入 pending | 通过 |
| 批准/拒绝/过期/重复 | 通过 |
| 不阻塞 HTTP | 通过（真实 interrupt + checkpoint） |
| 审批 Trace | 通过 |
| 解释基于真实字段 | 通过 |
| 结构化风险 | 通过 |
| 阶段五评估回归 + 阶段六指标 | 通过 |
| MCP/审批/解释/风险测试 | 通过 |
| README/架构/配置/API/MCP/HITL/Docker 文档 | 通过 |
| 默认无真实 API Key | 通过 |
| 没有过度声明生产级 | 通过 |
| 未提前实现 A2A/MoE/分布式 | 通过 |

## 9. 当前限制

- ApprovalStore 和 InMemorySaver 都是进程内存；重启丢失，不支持多副本恢复。
- 没有生产 RBAC、组织/角色/通知、审批升级和多租户。
- MCP 没有 OAuth/TLS/限流/审计集群；streamable HTTP 仅本机演示。
- HITL 高风险由营销合规触发；默认 demo 商品通常不触发，审批 API 可直接演示状态机。
- 规则解释和风险检测不是专业模型。
- 真实 stdio 验证在 Windows 沙箱外执行；普通受限制环境无法创建命名管道。
- Docker 实际构建/启动未验证。
- 真实 LLM、PostgreSQL/MySQL 未验证。
- 没有 A2A、MoE、量化、边缘推理或分布式可观测性。

## 10. 结论

阶段六的四个核心能力（MCP、HITL、可解释推荐、风险输出）均可离线运行、可测试、
可演示；阶段一至五兼容。生产化仍需鉴权、持久化审批/checkpoint、通知、MCP 集群和
真实基础设施验证。
