import type { WorkflowResponse } from "../api/types";
import { sourceLabel, statusLabel, statusTone } from "../format";
import { Badge } from "./Badge";

export function WorkflowStatus({ workflow }: { workflow: WorkflowResponse | null }) {
  if (!workflow) return <section className="panel muted">尚无工作流结果。</section>;
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>工作流状态</h2>
        <Badge tone={statusTone(workflow.workflow_status)}>
          {statusLabel(workflow.workflow_status)}
        </Badge>
      </div>
      <div className="stat-grid">
        <div><span>工作流编号</span><strong>{workflow.request_id}</strong></div>
        <div><span>执行状态</span><strong>{statusLabel(workflow.status)}</strong></div>
        <div><span>是否降级</span><strong>{workflow.degraded ? "是" : "否"}</strong></div>
        <div><span>审批状态</span><strong>{statusLabel(workflow.approval_status)}</strong></div>
        <div><span>数据来源</span><strong>{sourceLabel(workflow.data_source)}</strong></div>
        <div><span>总耗时</span><strong>{workflow.total_latency_ms.toFixed(1)} 毫秒</strong></div>
      </div>
      {workflow.approval_id && <p className="note">审批编号：{workflow.approval_id}</p>}
      {workflow.warnings.length > 0 && (
        <div className="alert alert-warn">警告：{workflow.warnings.join("，")}</div>
      )}
      {workflow.errors.length > 0 && (
        <div className="alert alert-error">错误：{workflow.errors.join("，")}</div>
      )}
      <details>
        <summary>执行轨迹编号（{workflow.trace_ids.length} 条）</summary>
        <code className="wrap">{workflow.trace_ids.join("\n")}</code>
      </details>
      <p className="note">展示请求完成后的汇总，不伪造实时智能体进度。</p>
    </section>
  );
}
