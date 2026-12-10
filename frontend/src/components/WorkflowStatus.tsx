import type { WorkflowResponse } from "../api/types";
import { statusTone } from "../format";
import { Badge } from "./Badge";

export function WorkflowStatus({ workflow }: { workflow: WorkflowResponse | null }) {
  if (!workflow) return <section className="panel muted">尚无工作流结果。</section>;
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>工作流状态</h2>
        <Badge tone={statusTone(workflow.workflow_status)}>{workflow.workflow_status}</Badge>
      </div>
      <div className="stat-grid">
        <div><span>workflow_id</span><strong>{workflow.request_id}</strong></div>
        <div><span>status</span><strong>{workflow.status}</strong></div>
        <div><span>degraded</span><strong>{workflow.degraded ? "是" : "否"}</strong></div>
        <div><span>approval</span><strong>{workflow.approval_status}</strong></div>
        <div><span>data_source</span><strong>{workflow.data_source}</strong></div>
        <div><span>latency</span><strong>{workflow.total_latency_ms.toFixed(1)} ms</strong></div>
      </div>
      {workflow.approval_id && <p className="note">approval_id: {workflow.approval_id}</p>}
      {workflow.warnings.length > 0 && (
        <div className="alert alert-warn">warnings: {workflow.warnings.join(", ")}</div>
      )}
      {workflow.errors.length > 0 && (
        <div className="alert alert-error">errors: {workflow.errors.join(", ")}</div>
      )}
      <details>
        <summary>Trace IDs（{workflow.trace_ids.length}）</summary>
        <code className="wrap">{workflow.trace_ids.join("\n")}</code>
      </details>
      <p className="note">展示请求完成后的摘要，不伪造实时 Agent 进度。</p>
    </section>
  );
}
