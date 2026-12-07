# HITL 审批流程

## 1. 业务场景

阶段六只实现一个真实适合人工审核的场景：

**高风险营销文案发布前人工审核。**

MarketingAgent 继续负责生成文案和基础敏感词检查。若
`compliance_passed=false`，RiskAssessor 将其标记为高风险，工作流在
`approval_gate` 暂停，等待人工批准或拒绝。

这里没有真实广告发布；“批准”只表示允许工作流继续聚合已完成结果。

## 2. 状态

```text
not_required
pending
approved
rejected
expired
cancelled
```

规则：

```text
not_required: 不需要审批
pending → approved | rejected | expired | cancelled
approved/rejected: 终态，不能回到 pending
rejected: 不能直接变 approved
过期: 不能再批准
重复审批: 409
不存在: 404
非授权 operator: 403
```

## 3. 数据结构

`ApprovalRequest`：

```text
approval_id
workflow_id
trace_id
user_id
request_type
target_id
reason
risk_level
proposed_action
status
created_at
expires_at
decided_at
decided_by
decision_reason
```

不保存完整敏感 Prompt、API Key、Token 或密码。

`ApprovalStore` 当前只有 `InMemoryApprovalStore`：

- 进程内、线程锁保护。
- 默认 TTL 1800 秒。
- 重启丢失。
- 不是持久化工作流系统。

## 4. 创建与查询

直接创建（演示/集成测试用）：

```powershell
$body = @{
  workflow_id = "demo-hitl-001"
  request_type = "marketing_release"
  target_id = "p-001"
  reason = "营销文案包含高风险词"
  proposed_action = "publish_marketing_copy"
  user_id = "u-demo-001"
  risk_level = "high"
} | ConvertTo-Json

$approval = Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8012/api/v1/approvals `
  -ContentType application/json -Body $body

$approval.approval_id
Invoke-RestMethod http://127.0.0.1:8012/api/v1/approvals/$($approval.approval_id)
```

工作流真实高风险路径也会在 `approval_gate` 中创建相同结构的审批记录，并在响应中
返回 `approval_id`。

## 5. 批准

```powershell
$decision = @{ operator_id = "demo-reviewer"; reason = "已人工复核" } | ConvertTo-Json
Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8012/api/v1/approvals/$($approval.approval_id)/approve `
  -ContentType application/json -Body $decision
```

批准后必须显式恢复工作流：

```powershell
Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8012/api/v1/workflows/demo-hitl-001/resume
```

## 6. 拒绝

```powershell
$decision = @{ operator_id = "demo-reviewer"; reason = "绝对化用语不可发布" } | ConvertTo-Json
Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8012/api/v1/approvals/$($approval.approval_id)/reject `
  -ContentType application/json -Body $decision

Invoke-RestMethod -Method Post `
  -Uri http://127.0.0.1:8012/api/v1/workflows/demo-hitl-001/resume
```

拒绝后工作流安全结束，保留已经计算出的商品/中间结果，但不继续发布营销文案。

## 7. 过期

超过 `APPROVAL_TTL_SECONDS` 后：

- `GET /approvals/{id}` 返回 expired。
- `approve/reject` 返回 409。
- `resume` 不能伪造成功；工作流返回 failed。

## 8. 工作流暂停与恢复

- HITL 启用时使用独立 LangGraph 图：`marketing → approval_gate → aggregate`。
- `approval_gate` 调用真实 `interrupt()`。
- Supervisor 使用 `InMemorySaver` 和 `thread_id=workflow_id`。
- 第一次请求返回 `workflow_status=pending_approval`，不会阻塞 HTTP。
- 审批 API 只更新服务端 store。
- resume 通过 `Command(resume=...)` 重新进入 checkpoint。
- resume 参数只携带 approval ID；审批状态以服务端 store 为准。
- 阶段三默认图保持不变；测试 fixture 默认关闭 HITL，阶段六测试显式开启。

## 9. 授权边界

本阶段只有一个 demo reviewer 配置：

```env
APPROVAL_REVIEWER_ID=demo-reviewer
```

不是完整 RBAC：

- 没有登录、组织、角色继承、多租户。
- 没有审批通知、升级、代办、审计导出。
- 不能把 `operator_id` 当作生产身份认证。
- 生产接入应在 API 网关/身份系统中做认证，再映射到审批服务。

## 10. 可演示流程

1. 启动 API。
2. `POST /api/v1/approvals` 创建 pending。
3. `GET` 查看 pending。
4. 用 `demo-reviewer` 批准或拒绝。
5. 重复审批展示 409。
6. 用其他 operator 展示 403。
7. 工作流高风险路径展示 `pending_approval`、resume 和 rejected/failed。

高风险营销触发条件来自 MarketingAgent 的合规检查；普通演示商品通常不会触发，
因此审批 API 也提供直接创建入口用于演示状态机。
