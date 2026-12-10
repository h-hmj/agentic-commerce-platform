import type { TraceResponse } from "../api/types";
import { redactSensitive, truncate } from "../format";

export function TracePanel({ traces }: { traces: TraceResponse[] }) {
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>Trace 与 Tool Calling</h2>
        <span className="note">{traces.length} traces</span>
      </div>
      {traces.length === 0 ? (
        <p className="muted">没有可展示的 Trace。</p>
      ) : (
        traces.map((trace) => (
          <details className="trace" key={trace.trace_id}>
            <summary>
              {trace.agent_name} · {trace.status} · {trace.latency_ms.toFixed(1)}ms
            </summary>
            <p className="note">trace_id: {trace.trace_id}</p>
            <div className="stat-grid">
              <div><span>mock llm</span><strong>{trace.used_mock_llm ? "是" : "否"}</strong></div>
              <div><span>real llm</span><strong>{trace.used_real_llm ? "是" : "否"}</strong></div>
              <div><span>data_source</span><strong>{trace.data_source ?? "-"}</strong></div>
              <div><span>degraded</span><strong>{trace.degraded ? "是" : "否"}</strong></div>
              <div><span>retry_count</span><strong>{trace.retry_count}</strong></div>
              <div><span>security_risk</span><strong>{trace.security_risk}</strong></div>
            </div>
            {trace.warnings.length > 0 && <p className="warn-text">{trace.warnings.join(", ")}</p>}
            {trace.error_code && <p className="danger-text">error_code: {trace.error_code}</p>}
            {trace.security_events.length > 0 && (
              <div className="alert alert-warn">
                security: {trace.security_events.map((event) => event.event_type).join(", ")}
              </div>
            )}
            {trace.tool_calls.map((call, index) => (
              <details className="tool-call" key={`${call.tool_name}-${index}`}>
                <summary>{call.tool_name} · {call.status} · {call.latency_ms.toFixed(1)}ms</summary>
                <pre>{truncate(redactSensitive(call.arguments_summary), 700)}</pre>
                <pre>{truncate(redactSensitive(call.output_summary), 700)}</pre>
                {call.error_code && <p className="danger-text">error_code: {call.error_code}</p>}
              </details>
            ))}
          </details>
        ))
      )}
      <p className="note">Trace 来自后端内存；前端再次截断和过滤敏感字段。</p>
    </section>
  );
}
