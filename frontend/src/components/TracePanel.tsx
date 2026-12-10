import type { TraceResponse } from "../api/types";
import { agentLabel, redactSensitive, sourceLabel, statusLabel, truncate } from "../format";

export function TracePanel({ traces }: { traces: TraceResponse[] }) {
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>执行轨迹与工具调用</h2>
        <span className="note">共 {traces.length} 条轨迹</span>
      </div>
      {traces.length === 0 ? (
        <p className="muted">没有可展示的执行轨迹。</p>
      ) : (
        traces.map((trace) => (
          <details className="trace" key={trace.trace_id}>
            <summary>
              {agentLabel(trace.agent_name)} · {statusLabel(trace.status)} · {trace.latency_ms.toFixed(1)} 毫秒
            </summary>
            <p className="note">轨迹编号：{trace.trace_id}</p>
            <div className="stat-grid">
              <div><span>是否使用模拟模型</span><strong>{trace.used_mock_llm ? "是" : "否"}</strong></div>
              <div><span>是否使用真实模型</span><strong>{trace.used_real_llm ? "是" : "否"}</strong></div>
              <div><span>数据来源</span><strong>{sourceLabel(trace.data_source)}</strong></div>
              <div><span>是否降级</span><strong>{trace.degraded ? "是" : "否"}</strong></div>
              <div><span>重试次数</span><strong>{trace.retry_count}</strong></div>
              <div><span>安全检查结果</span><strong>{trace.security_risk === "none" ? "未发现风险" : trace.security_risk}</strong></div>
            </div>
            {trace.warnings.length > 0 && <p className="warn-text">提示：{trace.warnings.join("，")}</p>}
            {trace.error_code && <p className="danger-text">错误代码：{trace.error_code}</p>}
            {trace.security_events.length > 0 && (
              <div className="alert alert-warn">
                安全事件：{trace.security_events.map((event) => event.event_type).join("，")}
              </div>
            )}
            {trace.tool_calls.map((call, index) => (
              <details className="tool-call" key={`${call.tool_name}-${index}`}>
                <summary>{call.tool_name} · {statusLabel(call.status)} · {call.latency_ms.toFixed(1)} 毫秒</summary>
                <p className="note">输入摘要</p>
                <pre>{truncate(redactSensitive(call.arguments_summary), 700)}</pre>
                <p className="note">输出摘要</p>
                <pre>{truncate(redactSensitive(call.output_summary), 700)}</pre>
                {call.error_code && <p className="danger-text">错误代码：{call.error_code}</p>}
              </details>
            ))}
          </details>
        ))
      )}
      <p className="note">执行轨迹来自后端内存；前端会再次截断并过滤敏感字段。</p>
    </section>
  );
}
