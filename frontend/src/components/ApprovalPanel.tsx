import { useState } from "react";
import { api, type ApiError } from "../api/client";
import type { ApprovalRequest, WorkflowResponse } from "../api/types";
import { Badge } from "./Badge";

interface Props {
  approval: ApprovalRequest | null;
  workflow: WorkflowResponse | null;
  disabled: boolean;
  onApproval: (approval: ApprovalRequest) => void;
  onWorkflow: (workflow: WorkflowResponse) => void;
  onError: (error: ApiError) => void;
}

export function ApprovalPanel({ approval, workflow, disabled, onApproval, onWorkflow, onError }: Props) {
  const [reason, setReason] = useState("已人工复核演示文案");
  const [busy, setBusy] = useState(false);
  if (!workflow?.approval_required && !approval) return null;

  const run = async (action: () => Promise<void>) => {
    if (busy || disabled) return;
    setBusy(true);
    try {
      await action();
    } catch (error) {
      onError(error as ApiError);
    } finally {
      setBusy(false);
    }
  };

  const approve = () =>
    run(async () => {
      const approved = await api.approve(approval!.approval_id, "demo-reviewer", reason);
      onApproval(approved);
      if (workflow?.request_id) onWorkflow(await api.resume(workflow.request_id));
    });

  const reject = () =>
    run(async () => {
      const rejected = await api.reject(approval!.approval_id, "demo-reviewer", reason);
      onApproval(rejected);
      if (workflow?.request_id) onWorkflow(await api.resume(workflow.request_id));
    });

  const refresh = () =>
    run(async () => {
      if (!approval) return;
      const current = await api.approval(approval.approval_id);
      onApproval(current);
      if (workflow?.request_id) onWorkflow(await api.workflow(workflow.request_id));
    });

  const resume = () =>
    run(async () => {
      if (workflow?.request_id) onWorkflow(await api.resume(workflow.request_id));
    });

  return (
    <section className="panel approval-panel">
      <div className="panel-heading">
        <h2>HITL 人工审批</h2>
        <Badge tone={approval?.status === "pending" ? "warn" : "neutral"}>
          {approval?.status ?? workflow?.approval_status}
        </Badge>
      </div>
      <p className="alert alert-warn">工作流等待人工审批；HTTP 请求没有被阻塞。</p>
      {approval && (
        <div className="stat-grid">
          <div><span>approval_id</span><strong>{approval.approval_id}</strong></div>
          <div><span>workflow_id</span><strong>{approval.workflow_id}</strong></div>
          <div><span>risk_level</span><strong>{approval.risk_level}</strong></div>
          <div><span>reason</span><strong>{approval.reason}</strong></div>
          <div><span>proposed_action</span><strong>{approval.proposed_action}</strong></div>
          <div><span>expires_at</span><strong>{approval.expires_at}</strong></div>
        </div>
      )}
      <label>
        审批/拒绝原因
        <input value={reason} onChange={(event) => setReason(event.target.value)} />
      </label>
      <div className="button-row">
        <button className="primary" disabled={busy || disabled || approval?.status !== "pending"} onClick={approve}>
          批准并恢复
        </button>
        <button className="danger" disabled={busy || disabled || approval?.status !== "pending"} onClick={reject}>
          拒绝并结束
        </button>
        <button disabled={busy || disabled} onClick={refresh}>查询审批状态</button>
        <button disabled={busy || disabled} onClick={resume}>恢复工作流</button>
      </div>
      <p className="note">审批状态由后端 ApprovalStore 控制；前端不能直接修改或伪造批准。</p>
    </section>
  );
}
