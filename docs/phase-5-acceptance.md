# 阶段五验收记录

> 验收日期：2026-12-02（Asia/Shanghai）
>
> 结论：阶段五的离线安全、可靠性、评估、健康检查和 Dockerfile 静态配置通过测试。
> 真实 Redis 为可选验证；Docker daemon 在本机未运行，因此未实际构建镜像。

## 1. 实际执行结果

### 开发依赖

新环境必须先 bootstrap 构建工具，不能在裸 Python 3.12 venv 中直接使用
`--no-build-isolation`：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip setuptools wheel
.\.venv\Scripts\python.exe -m pip install --no-build-isolation -e ".[dev]"
```

当前可用环境执行安装命令成功：

```text
Successfully built agentic-commerce-platform
Successfully installed agentic-commerce-platform-0.1.0
```

如果环境没有 setuptools，会得到 `ModuleNotFoundError: No module named 'setuptools'`。
这不是业务代码错误，需先安装 setuptools/wheel。完整离线 wheelhouse 方案见
[开发环境安装](development-setup.md)。不要分发 `.venv`。

### 完整离线测试

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

实际结果：

```text
292 passed, 1 skipped, 1 warning in 6.50s
```

跳过项为可选真实 Redis 集成测试。warning 是第三方 Starlette TestClient 对 httpx
的弃用提示。

### 阶段一至阶段 4.5 回归

```powershell
.\.venv\Scripts\python.exe -m pytest tests/regression -q
```

```text
3 passed
```

### Lint

```powershell
py -3.12 -m ruff check src tests migrations
```

```text
All checks passed!
```

### 自动评估

```powershell
.\.venv\Scripts\python.exe -m agentic_commerce_platform.evaluation.run
```

实际结果：

```text
total=12 passed=12 failed=0
workflow_success_rate=1.0
valid_schema_rate=1.0
inventory_constraint_pass_rate=1.0
unauthorized_tool_call_rate=0.0
hallucinated_product_rate=0.0
fallback_correctness_rate=1.0
trace_completeness_rate=1.0
sensitive_data_leak_rate=0.0
retrieval_hit_rate=1.0
price_constraint_pass_rate=1.0
average_latency_ms（随机器调度变化）
```

这是离线 Mock/内存工程评估，不是线上 LLM 质量评估。

### Uvicorn 实际验证

启动端口 `8013`，验证：

```text
GET  /health                          -> healthy
POST /api/v1/recommend                -> skeleton, products=0
POST /api/v1/workflow/recommend       -> success, products=2, trace_ids=5, degraded=false
POST /api/v1/catalog/search (normal)  -> products=2
POST /api/v1/retrieval/search         -> candidates=2
GET  /api/v1/users/u-demo-001/profile -> 200, degraded=false
POST /api/v1/users/u-phase5/behaviors -> 201
POST /api/v1/users/u-evil/behaviors   -> 400 security_violation
GET  /api/v1/traces/missing           -> 404

高风险 Catalog：
  degraded=true
  warnings=prompt_injection_high_risk,tool_calls_blocked_by_security

高风险 Workflow：
  workflow_status=partial_success
  degraded=true
  catalog trace security_risk=high
  catalog tool_calls=0
  catalog security_events 非空
```

验证后已停止 Uvicorn，端口关闭。

### 真实 Redis

可选命令：

```powershell
$env:RUN_REDIS_INTEGRATION = "1"
.\.venv\Scripts\python.exe -m pytest -q
```

阶段四已验证真实 Redis 基础读写/TTL；阶段五没有修改 Redis 核心适配器。
阶段五启用真实 Redis 的全量结果为 `293 passed, 1 warning`。

### Docker

```powershell
docker --version
# Docker version 29.9.2

docker build -t agentic-commerce-platform:phase5 .
```

构建未完成：

```text
failed to connect to the docker API ... dockerDesktopLinuxEngine
```

Docker CLI 存在但 daemon 未运行。因此仅完成 Dockerfile 静态测试，不声称镜像已构建
或容器已启动。

## 2. 完成标准对照

| 标准 | 结果 |
| --- | --- |
| 默认 Mock 完全离线 | 通过 |
| 阶段一至 4.5 回归 | 通过 |
| 工具权限/最小权限服务端校验 | 通过 |
| 用户画像跨用户拒绝 | 通过 |
| Tool/Agent 输出 Schema | 通过（已有 + 新参数校验） |
| Prompt Injection 基础检测 | 通过 |
| 高风险阻断工具调用 | 通过 |
| LLM 超时/429/5xx/401/403/非法输出 | 通过 |
| Tool/Agent/Workflow 超时 | 通过 |
| 重试上限与只读限制 | 通过 |
| 降级 warning/degraded/data_source | 通过 |
| Trace 重试/安全/降级 | 通过 |
| Trace 脱敏 | 通过（阶段 4.5 + 阶段五） |
| 自动评估离线运行 | 通过 |
| 评估指标有定义/测试 | 通过 |
| README/配置/架构/验收文档 | 通过 |
| Dockerfile 启动定义 | 提供；未实际构建 |
| 无过度能力声明 | 通过 |
| 未提前实现 MCP/A2A/MoE/分布式 | 通过 |
| 新增代码有测试 | 通过 |

## 3. 新增测试覆盖

- `tests/unit/test_phase5_security.py`
  - 高风险/低风险/正常 Prompt 检测。
  - 高风险阻断 CatalogAgent 工具调用。
  - Trace security risk/events。
  - 不可信商品描述警告。
  - capability、current_user 数据范围、跨用户拒绝。
  - 每工具 max_calls。
  - 参数长度、limit、路径/Shell 注入。
  - 失败预算快速失败。
  - 只读 Tool 有限重试与 Trace 事件。
- `tests/unit/test_llm_providers.py`
  - 5xx 重试、401 不重试、重试上限、retry_count。
- `tests/unit/test_supervisor.py`
  - Workflow 总超时与结构化 failed state。
- `tests/integration/test_phase5_evaluation.py`
  - 健康检查扩展字段。
  - 自动评估指标与失败样本 reasons。
  - 高风险 Catalog/Workflow Trace。
  - Dockerfile 静态检查与离线 app factory。
- 原有阶段一至阶段 4.5 测试全部保留。

## 4. 安全边界

已实现的是：

- 关键词/正则 + 结构化安全决策的基础检测。
- 服务端 allowlist、capability、data_scope。
- 高风险工具阻断。
- 危险参数格式检查。
- Trace 脱敏与安全事件。

未实现的是：

- 完整 Prompt Injection 防御。
- 语义级意图安全模型。
- Prompt 加密、模型侧安全对齐、数据分类分级。
- 生产级 RBAC、租户隔离、审计、审批。
- 对所有自然语言绕过/编码绕过的保证。

## 5. 可靠性与降级

- LLM 超时/网络/5xx/429 有限重试；400/401/403/非法结构不重试。
- 只有只读工具重试；非只读工具不重试。
- Tool/Agent/Workflow 三层超时。
- 每请求失败预算，不使用跨用户全局熔断。
- 降级结果通过 warning、degraded、data_source 暴露。
- 同步 Repository 阻塞无法被 `asyncio.wait_for` 强制中断，这是已知限制。

## 6. 自动评估

数据集：`tests/fixtures/evaluation_cases.json`。

包含：正常 Catalog、正常 Electronics、空结果、高风险注入。

指标定义见 [阶段五架构](phase-5-architecture.md)。评估结果可序列化，失败样本输出
`reasons`。不把该结果描述为真实 LLM 质量或线上 SLA。

## 7. 健康检查

`GET /health` 保留原有 status/app/version/environment，并新增配置可见性字段。
不发起真实 LLM、Redis 或数据库连接。

## 8. Docker

已提供：

- `Dockerfile`：`python:3.12-slim`、非 root 未强制（当前以镜像默认用户运行）、
  `uvicorn`、HEALTHCHECK。
- `.dockerignore`：排除 `.env`、`.venv`、data、tests 等。

未完成：

- 实际 `docker build`，因为本机 Docker daemon 未运行。
- 容器启动验证。
- Docker Compose（本阶段不要求）。

## 9. 外部依赖与敏感信息

- 默认测试不访问真实网络。
- 默认不要求 API Key/Redis/PostgreSQL/外部向量库。
- 真实 LLM 协议通过 `httpx.MockTransport` 验证。
- 真实 Redis 仅可选显式开启。
- 仓库无真实 API Key；测试使用运行时生成的非真实值。
- 健康检查不泄露密钥。
- Trace 对 api_key/password/token/authorization 等键脱敏。

## 10. 当前未实现与技术债

- 完整 Prompt Injection/内容安全防御。
- 生产级鉴权、RBAC、多租户、审计和限流。
- 分布式熔断、Redis 集群、跨进程 Trace。
- 异步 Repository；同步阻塞无法被超时中断。
- 真实 LLM 质量评估、在线评估平台、SLA。
- HITL、Checkpoint、Kafka、Prometheus/OpenTelemetry。
- Docker 实际构建/运行验证。
- 真实 PostgreSQL/MySQL 和外部向量数据库集成。

## 11. 最终声明

阶段五实现的是可离线验证的基础安全、可靠性、Trace 增强和工程评估，不是完整生产
安全平台、在线评估平台或分布式可观测性系统。所有能力边界已在 README 和架构文档
中明确标注。
