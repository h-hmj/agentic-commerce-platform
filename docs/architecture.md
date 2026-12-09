# agentic-commerce-platform 最终架构

> 本文描述阶段七完成时的实际架构。阶段一至阶段六的历史细节仍保留在各自文档中；
> 本文是面试和最终交付的主架构文档。

## 1. 系统总体架构

```mermaid
flowchart TB
    Client[Browser / curl / MCP Client] --> API[FastAPI API :8000]
    Client --> MCP[MCP FastMCP :stdio or :8020/mcp]
    API --> Services[Application Services]
    MCP --> Tools[ToolRegistry + ToolExecutor]
    Services --> Supervisor[SupervisorOrchestrator]
    Services --> Tools
    Supervisor --> Graph[LangGraph StateGraph]
    Graph --> Agents[5 Professional Agents]
    Agents --> Repos[Repositories / Services]
    Tools --> Repos
    Repos --> Memory[InMemory / SQLite]
    Repos --> Redis[Redis optional]
    Repos --> Vector[Deterministic local vector index]
    Graph --> Approvals[InMemory ApprovalStore]
    API --> Trace[In-memory TraceStore]
    MCP --> Trace
    Graph --> Trace
    Approvals --> Trace
```

分层：

```text
api → services / orchestration → agents → domain ports → infrastructure
```

依赖方向向下。Agent 不创建 Repository、LLM、ToolRegistry 或 HTTP Client。

## 2. LangGraph 主工作流

```mermaid
flowchart LR
    Start([START]) --> Init[initialize_request]
    Init --> Profile[user_profile]
    Init --> Catalog[catalog]
    Profile --> Rec[recommendation]
    Catalog --> Rec
    Rec -->|有候选| Inv[inventory]
    Rec -->|空/失败| Agg[aggregate]
    Inv --> Filter[inventory_filter]
    Filter -->|有可售商品| Marketing[marketing]
    Filter -->|空/失败| Agg
    Marketing --> Agg
    Agg --> End([END])
```

真实代码：`src/agentic_commerce_platform/orchestration/graph.py`。

- 8 个主节点。
- profile/catalog 并行 fan-out，recommendation fan-in。
- 条件路由：空结果/失败跳过后续节点。
- HITL 启用时使用独立变体：`marketing → approval_gate → aggregate`，主图不变。
- 不会因为等待人工而 sleep 或阻塞 HTTP。

## 3. 五 Agent 职责

```mermaid
flowchart TB
    Profile[UserProfileAgent] --> Rec[RecommendationAgent]
    Catalog[CatalogAgent] --> Rec
    Rec --> Inventory[InventoryAgent]
    Inventory --> Marketing[MarketingAgent]
    Marketing --> Response[WorkflowRecommendationResponse]
```

| Agent | 职责 | 主要数据 |
| --- | --- | --- |
| UserProfileAgent | 规则画像、行为优先级、记忆来源 | 行为、画像、记忆 |
| CatalogAgent | 结构化/RAG 搜索、可选 Tool Calling | 商品目录、向量索引 |
| RecommendationAgent | 规则排序、多样性、解释 | 画像、候选商品、检索分数 |
| InventoryAgent | 库存可用性、低库存告警 | 库存 Repository |
| MarketingAgent | 文案、基础合规词检查 | 最终商品、画像风格 |

排序不交给 LLM；LLM 主要用于文案/工具选择/可选解释。

## 4. Tool Calling 流程

```mermaid
sequenceDiagram
    participant A as Agent
    participant R as ToolRegistry
    participant P as ToolCallPolicy
    participant E as ToolExecutor
    participant S as Service/Repository
    participant T as TraceStore

    A->>R: 请求工具名
    R->>R: allowlist 检查
    R->>P: capability / data_scope
    P-->>E: 允许
    E->>E: Pydantic 参数校验
    E->>S: 执行
    S-->>E: 输出
    E->>T: tool_call + retry/error
    E-->>A: ToolExecutionResult
```

现有工具：

```text
search_catalog
check_inventory
get_user_profile
```

只读工具才允许有限重试；失败预算按请求隔离。

## 5. RAG 检索流程

```mermaid
flowchart LR
    Query[Query + filters] --> Embed[Deterministic embedding]
    Embed --> Vector[Local/SQLite vector search]
    Vector --> Candidates[Candidates + scores]
    Candidates --> Filter[Repository filters]
    Filter --> Rank[RecommendationAgent]
    Vector -->|failure/empty| Keyword[Keyword fallback]
    Keyword --> Rank
```

边界：

- 确定性哈希 Embedding，不是生产语义模型。
- 本地/ SQLite 向量索引，不是向量数据库集群。
- RAG 是召回辅助，排序仍由规则 Agent 决定。
- 失败显式 warning + degraded，不伪造候选。

## 6. 用户画像与记忆流程

```mermaid
flowchart LR
    Behavior[Behavior API] --> Repo[Behavior repository]
    Behavior --> Memory[InMemory / Redis]
    Repo --> Profile[ProfileService]
    Memory --> Profile
    Profile --> Cache[Profile cache]
    Profile --> Agent[UserProfileAgent]
    Agent --> Rec[RecommendationAgent]
```

- Redis 可选；不可用时显式降级到 InMemory/数据库。
- profile 来源通过 `profile_source`、`memory_source`、`data_source` 暴露。
- 画像解释不是事实本身；LLM 不可用时规则画像保留。
- 当前测试默认不依赖 Redis；可选真实 Redis 已单独验证。

## 7. MCP Server 流程

```mermaid
sequenceDiagram
    participant C as MCP Client
    participant M as FastMCP
    participant X as ToolExecutor
    participant R as Repository
    participant T as Trace

    C->>M: list_tools / call_tool
    M->>M: Pydantic input schema
    M->>X: execute(tool_name, args)
    X->>X: allowlist/capability/current_user/security
    X->>R: read data
    R-->>X: structured output
    X->>T: trace_id + tool call
    X-->>M: MCPToolResponse
    M-->>C: structured content
```

- MCP 是外部协议入口；内部 Tool Calling 是 Agent 执行入口。
- MCP 不复用第二套数据，不创建隐藏 Agent/Repository。
- 默认 stdio；可选 streamable HTTP `/mcp`，端口 8020。
- 不是 A2A，不是生产 MCP 集群。

## 8. HITL 审批与 interrupt/resume

```mermaid
stateDiagram-v2
    [*] --> pending: high-risk marketing
    pending --> approved: approve
    pending --> rejected: reject
    pending --> expired: TTL
    pending --> cancelled: cancel
    approved --> resumed: workflow resume
    rejected --> ended: safe end
    expired --> failed: no success
    cancelled --> failed: no success
    resumed --> [*]
    ended --> [*]
    failed --> [*]
```

```mermaid
sequenceDiagram
    participant U as User/API
    participant G as LangGraph
    participant A as ApprovalStore
    participant T as Trace

    U->>G: workflow/recommend
    G->>G: marketing compliance aware
    G->>A: create pending approval
    G-->>U: pending_approval + approval_id
    U->>A: approve/reject
    A->>T: approval event
    U->>G: workflows/{id}/resume
    G->>A: read authoritative status
    G-->>U: approved/rejected response
```

关键：

- 真实 `interrupt()`。
- `InMemorySaver` checkpoint，`thread_id=workflow_id`。
- `Command(resume={"approval_id": ...})`。
- 审批状态以服务端 store 为准，客户端不能伪造 approved。
- 内存状态，重启丢失。

## 9. 失败、降级与 Trace

```mermaid
flowchart LR
    Request --> Security{Security}
    Security -->|high risk| Block[Block tools + warning]
    Security -->|ok| LLM[LLM / Tool]
    LLM -->|timeout/5xx| Retry[Bounded retry]
    Retry -->|fail| Fallback[Safe fallback]
    LLM -->|success| Result[Normal result]
    Fallback --> Risk[degraded + risk + warning]
    Block --> Risk
    Result --> Trace[Trace]
    Risk --> Trace
```

- 安全：基础 Prompt 检测、capability、data_scope、参数校验。
- LLM：有限重试/超时；Tool：只读有限重试、超时、失败预算。
- Agent/Workflow：显式超时。
- 降级：`degraded`、warning、`data_source`。
- Trace：内存、最多 500 条、脱敏、截断、失败不影响主流程。

## 10. 数据与来源

```text
in_memory_demo  ← 默认演示
database        ← USE_REAL_ADAPTERS=true
redis           ← optional memory
local vector    ← deterministic embeddings
mock            ← MockLLMProvider
openai_compatible ← real provider when explicitly configured
```

所有响应显式暴露数据来源，不能把 demo 数据描述成真实生产数据。

## 11. 明确边界

- 不是生产分布式系统或 SLA 平台。
- 没有 A2A、MoE、量化、真实支付/订单/物流。
- MCP 是开发演示服务，不是生产集群。
- 基础安全检测不是完整安全体系。
- 规则解释不是 LLM 推理；风险检测不是专业风控。
- 审批/Trace 是内存状态，不是持久化审计。
- Dockerfile 可通过静态检查不等于镜像已实际构建运行。

## 12. 阶段文档

- [阶段一架构](phase-1-acceptance.md)
- [阶段二](phase-2-architecture.md)
- [阶段三](phase-3-architecture.md)
- [阶段四](phase-4-architecture.md)
- [阶段 4.5](phase-4.5-architecture.md)
- [阶段五](phase-5-architecture.md)
- [阶段六](phase-6-architecture.md)
- [阶段七](phase-7-architecture.md)
