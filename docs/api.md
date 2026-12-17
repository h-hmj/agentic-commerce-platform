# API 文档

FastAPI OpenAPI：`http://127.0.0.1:8000/docs`。

所有错误使用统一 envelope：

```json
{
  "request_id": "...",
  "error": {
    "code": "approval_conflict",
    "message": "...",
    "details": null
  }
}
```

## 旧接口（保持兼容）

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 健康与配置可见性，不探测外部服务 |
| POST | `/api/v1/recommend` | 阶段一 skeleton |
| POST | `/api/v1/workflow/recommend` | LangGraph 多 Agent 工作流 |
| POST | `/api/v1/catalog/search` | 结构化/RAG 商品搜索 |
| POST | `/api/v1/retrieval/search` | RAG 候选和来源 |
| GET | `/api/v1/users/{user_id}/profile` | 画像 |
| POST | `/api/v1/users/{user_id}/behaviors` | 行为事件 |
| GET | `/api/v1/traces/{trace_id}` | 内存执行轨迹，404 不存在 |
| GET | `/api/v1/mcp/info` | MCP 演示元数据；不执行工具 |

`/health` 额外返回 `vector_store_type`（`local` 或 `qdrant`），仅表示配置，
不主动连接 Qdrant。Qdrant 配置与启动方式见 [向量存储文档](vector-store.md)。

### 前端演示字段

`POST /api/v1/workflow/recommend` 的 `context.demo_high_risk=true` 是显式演示开关：
它把营销文案标记为非合规，从而触发**真实** HITL 审批路径；默认 false，不影响普通请求。
可选 `context.min_price` / `context.max_price` 会把价格范围传给 catalog 商品检索；
不传时保持旧行为。前端也可以使用 `GET /api/v1/mcp/info` 展示后端 ToolRegistry
的 MCP 元数据。

## 阶段六接口

### POST /api/v1/approvals

创建 pending 审批。用于演示/集成测试；高风险工作流也会自动创建。

```json
{
  "workflow_id": "demo-1",
  "request_type": "marketing_release",
  "target_id": "p-001",
  "reason": "high risk copy",
  "proposed_action": "publish_marketing_copy",
  "user_id": "u-demo-001",
  "risk_level": "high"
}
```

201 返回完整 `ApprovalRequest`。

### GET /api/v1/approvals/{approval_id}

200 pending/approved/rejected/expired/cancelled；404 不存在。

### POST /api/v1/approvals/{approval_id}/approve

```json
{"operator_id": "demo-reviewer", "reason": "reviewed"}
```

- 200 approved
- 403 operator 未授权
- 404 不存在
- 409 重复/过期/非 pending
- 422 参数错误

### POST /api/v1/approvals/{approval_id}/reject

同 approve；拒绝为终态，不能再批准。

### GET /api/v1/workflows/{workflow_id}

返回最近一次进程内工作流响应，包括 pending/approved/rejected 和风险/解释字段。
404 表示本进程没有记录。

### POST /api/v1/workflows/{workflow_id}/resume

审批完成后恢复真实 LangGraph checkpoint。

- 200 恢复后的工作流响应
- 404 approval/workflow 不存在
- 409 approval 仍 pending
- 过期 approval 恢复为 failed，不伪造成功

## 多轮会话接口

```text
POST /api/v1/conversations
GET  /api/v1/conversations/{conversation_id}
POST /api/v1/conversations/{conversation_id}/messages
```

- 创建会话时可传 `query` 作为初始需求；首条 `预算 100` 等价格消息会保留该 query。
- 会话保存在后端进程内存中，重启后端会丢失。
- `POST /messages` 返回助手回复、当前 query/价格上下文、意图（`intent`）、
  意图来源（`intent_source`: `llm` 或 `rule`）和完整 workflow 响应。
- 优先调用 LLM 解析结构化 `ConversationIntent`；严格字段校验失败、超时或模型失败时
  回退到规则解析。
- 支持 `再便宜一点`、`预算 100`、`最少 50`、`只看有货的`、`换一批`。
- 追问复用原 query；新的普通需求会切换 query 并清空旧价格条件。
- LLM 只决定追问意图，不决定商品、库存、价格等业务事实。

## 工作流新字段

```text
explanations
risk_assessment
approval_required
approval_id
approval_status
```

`explanations.<product_id>` 新增可选 `retrieval_score`（0–1 的语义检索分数），
用于前端展示检索来源和分数；旧响应缺少该字段时前端仍可正常显示。

原有字段语义不变。

## 状态

```text
workflow_status: running | success | partial_success |
                 pending_approval | rejected | failed
approval_status: not_required | pending | approved |
                 rejected | expired | cancelled
```

## 错误码

```text
approval_forbidden
approval_not_found
approval_conflict
approval_expired
validation_error
internal_error
```

不返回异常堆栈、完整 Prompt、API Key、Token 或密码。
