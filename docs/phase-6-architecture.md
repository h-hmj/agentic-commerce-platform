# 阶段六：MCP 服务化、人机协同与可解释推荐

## 1. 范围

阶段六在阶段一至阶段五之上增量增加：

- 官方 Python MCP SDK 实现的最小只读 MCP Server。
- stdio 默认 Transport，以及可选 streamable HTTP。
- 复用现有 ToolRegistry、ToolExecutor、Repository、权限、安全检查和 Trace 的
  三个 MCP 工具。
- 真实 LangGraph `interrupt()` + `InMemorySaver` 的高风险营销文案审批暂停/恢复。
- 进程内存 ApprovalStore、审批状态机和审批 API。
- 规则可解释推荐 `ProductExplanation`。
- 结构化 `RiskAssessment`。
- 阶段六 Trace、评估、配置、Docker 和文档。

明确不实现：

- A2A、分布式 Agent 网络。
- 生产级 MCP 集群、RBAC、多租户、审批持久化。
- 真实广告发布、支付、订单、退款、物流。
- 完整 Prompt Injection/内容安全平台。
- 专业风控模型、LLM 自由推理事实、在线评估平台。

## 2. MCP 与内部 Tool Calling 的区别

```text
普通业务 API
  → FastAPI service
  → Agent
  → ToolRegistry
  → ToolExecutor
  → Repository / Service

MCP Client
  → MCP protocol / FastMCP
  → MCP tool adapter
  → ToolRegistry
  → ToolExecutor
  → Repository / Service
```

MCP 是外部协议入口，不是第二套业务数据，也不是 A2A。MCP 工具没有自己的
Repository、Agent 或 LLM；它通过显式注入的 `Phase4Resources` 复用现有实现。

## 3. MCP Server

依赖：`mcp>=1.16,<2.0`，本机验证版本 `1.16.0`。

文件：

```text
src/agentic_commerce_platform/mcp_server.py
```

工具：

| 工具 | 能力 | 输入 Schema | 输出 |
| --- | --- | --- | --- |
| `search_catalog` | `catalog:read` | query/category/limit/in_stock_only | 商品列表、source、retrieval_source、warnings |
| `check_inventory` | `inventory:read` | product_id | found、stock、source、warnings |
| `get_user_profile` | `profile:read` | user_id | found、profile、source、warnings |

所有工具：

- 使用 Pydantic 输入模型（ToolDefinition 的 input_model）。
- 经过 ToolRegistry allowlist。
- 经过 `ToolCallPolicy` capability 和 `current_user` 数据范围。
- 使用 `mcp_client` 服务端身份，客户端不能自行声明 capability。
- 经过 `InputSafetyChecker`（至少 search query）。
- 经过 ToolExecutor 的超时、重试、失败预算和 Trace。
- 返回 `MCPToolResponse`：success、tool_name、request_id、trace_id、data、
  data_source、warnings、error_code、error_message。

`mcp_client` 的固定能力：

```text
catalog:read
inventory:read
profile:read
```

`get_user_profile` 只能读取 `MCP_USER_ID` 对应当前用户；跨用户返回
`tool_user_scope_denied`，不泄露用户存在性。

## 4. MCP Transport

- 默认 `stdio`：适合 Claude Desktop、Cline、Continue 等本地 MCP Client。
- 可选 `streamable-http`：FastMCP 在 `MCP_HOST:MCP_PORT` 上提供 `/mcp`。
- 默认 `MCP_ENABLED=false`；必须显式开启。
- stdio 使用 stdout 传输协议，日志只应写 stderr；不要把调试输出写到 stdout。
- streamable HTTP 默认绑定 `127.0.0.1`，没有生产鉴权；不是公网服务。

启动命令见 [MCP 使用文档](mcp.md)。

## 5. HITL 场景

选择 **高风险营销文案发布前人工审核**：

- MarketingAgent 的 `compliance_passed=false` 表示检测到 prohibited term。
- RiskAssessor 产生 `marketing_compliance_requires_approval` 和
  `approval_required`。
- HITL 图在 marketing 后进入 `approval_gate`，而不是直接 aggregate。
- 低风险/中风险自动通过；高风险进入 pending。
- 不实现真实发布；批准只表示“允许继续聚合”，不是真实广告上线。

## 6. LangGraph 暂停与恢复

默认阶段三图不变：

```text
... marketing → aggregate → END
```

启用 HITL 时使用独立图：

```text
... marketing → approval_gate → aggregate → END
```

`approval_gate_node` 调用真实：

```python
from langgraph.types import interrupt
interrupt({...})
```

Supervisor 使用：

- `InMemorySaver` checkpointer。
- `thread_id = workflow request_id`。
- 首次运行 `astream` 收到 `__interrupt__`，返回 `pending_approval`。
- 审批 API 只修改服务端 ApprovalStore。
- `POST /api/v1/workflows/{id}/resume` 使用 `Command(resume={"approval_id": ...})`
  恢复同一 checkpoint。
- 恢复时节点重新读取 ApprovalStore；客户端不能通过 resume 参数伪造 approved。

这不是普通函数 sleep/轮询，也没有让 HTTP 请求等待人工。

## 7. 审批状态机

```text
not_required
pending ──approve──→ approved
        ├─reject───→ rejected
        ├─TTL──────→ expired
        └─cancel───→ cancelled
```

规则：

- pending 只能到 approved/rejected/expired/cancelled。
- approved/rejected 不能回到 pending。
- rejected 不能直接变 approved。
- 重复审批返回 409。
- 不存在返回 404。
- 非 demo reviewer 返回 403。
- 过期不能批准，返回 409。
- 决策记录 operator、时间、原因。
- 审批记录不保存完整 Prompt 或 API Key。

ApprovalStore 为 `InMemoryApprovalStore`；重启丢失，不是持久化工作流。

## 8. 推荐解释

`ProductExplanation` 字段：

```text
product_id
reasons
matched_profile_tags
matched_product_tags
price_reason
inventory_reason
retrieval_source
rule_version = rec-rules-v1
explanation_source = rule_based
```

来源仅限：

- UserProfileOutput 的 preferred_categories、recent_interests、price_range。
- Product 的 category、tags、price、stock。
- Retrieval sources/scores。
- RecommendationAgent 规则命中原因。

不调用 LLM 生成事实；解释失败只写 warning，不改变商品排序或伪造结果。

## 9. 风险输出

`RiskAssessment`：

```text
level: low | medium | high | critical
risk_codes: low_stock, missing_stock, high_price, empty_result,
            insufficient_profile, rag_degraded, llm_degraded,
            tool_failure, approval_required
warnings
data_source
requires_approval
approval_id
```

规则是轻量业务启发式，不是专业风控；风险提示不能替代真实安全保证。

## 10. Trace

新增事件：

- MCP 请求/工具调用（`mcp_client` trace + tool_calls）。
- `approval_created`。
- `approval_approved` / `approval_rejected`。
- `approval_expired` / `approval_cancelled`（由状态/服务记录）。
- `workflow_paused` / `workflow_resumed`。
- 推荐解释失败 warning（不改变主流程）。
- 风险字段写入工作流响应，可追溯到 data_source 和 rule version。

Trace 仍为内存 500 条、脱敏、截断、失败隔离。

## 11. 自动评估

阶段五指标保留，新增：

- approval_required_rate
- approval_success_rate
- approval_rejection_rate
- expired_approval_rate
- unauthorized_approval_rate
- mcp_tool_schema_valid_rate
- mcp_tool_permission_violation_rate
- explanation_grounded_rate
- risk_detection_rate
- human_intervention_trace_completeness_rate

评估使用 Mock/内存，不访问真实 MCP Client、网络、Key 或 Redis。

## 12. 配置

```env
MCP_ENABLED=false
MCP_TRANSPORT=stdio
MCP_HOST=127.0.0.1
MCP_PORT=8020
MCP_USER_ID=u-demo-001
HITL_ENABLED=true
APPROVAL_TTL_SECONDS=1800
APPROVAL_STORE_TYPE=in_memory
APPROVAL_REVIEWER_ID=demo-reviewer
EXPLANATION_ENABLED=true
RISK_ASSESSMENT_ENABLED=true
```

MCP 关闭默认；HITL 默认启用。测试 fixture 显式关闭 HITL 以保持阶段一至五原图路径，
阶段六测试显式开启并测试真实 interrupt。

## 13. API 兼容

旧接口全部保留；新增：

```text
POST /api/v1/approvals
GET  /api/v1/approvals/{approval_id}
POST /api/v1/approvals/{approval_id}/approve
POST /api/v1/approvals/{approval_id}/reject
GET  /api/v1/workflows/{workflow_id}
POST /api/v1/workflows/{workflow_id}/resume
```

错误统一使用项目 ErrorResponse：400/403/404/409/422/500。审批错误不会返回内部堆栈。

## 14. Docker

- 同一镜像可启动 FastAPI 或独立 MCP Server。
- 默认 `MCP_ENABLED=false`，不自动启动 MCP。
- API 暴露 8000，MCP HTTP 暴露 8020。
- stdio MCP 适合 `docker run -i`，不要用 `-d`。
- 未完成实际 Docker 镜像构建的机器必须如实说明，不能把 Dockerfile 静态检查当构建成功。

## 15. 明确边界

- MCP 不是 A2A，也不是生产工具平台。
- 内存 ApprovalStore 不是持久化审批系统。
- 真实 LangGraph interrupt 只保证单进程 InMemorySaver 范围。
- 规则解释不是 LLM 推理；风险检测不是专业风控。
- 未实现生产 RBAC、审批人组织架构、消息通知和多租户。
- 当前系统不是生产级分布式部署。
