import type { McpInfo } from "../api/types";
import { redactSensitive, truncate } from "../format";

export function McpPanel({ info }: { info: McpInfo | null }) {
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>MCP 信息</h2>
        <span className="note">{info ? (info.enabled ? "enabled" : "disabled") : "未加载"}</span>
      </div>
      {!info ? (
        <p className="muted">尚未从后端读取 MCP 元数据。</p>
      ) : (
        <>
          <div className="stat-grid">
            <div><span>transport</span><strong>{info.transport}</strong></div>
            <div><span>current user</span><strong>{info.user_id}</strong></div>
            <div><span>tools</span><strong>{info.tools.length}</strong></div>
          </div>
          {info.tools.map((tool) => (
            <details key={tool.name}>
              <summary>{tool.name}</summary>
              <p>{tool.description}</p>
              <p className="note">
                capability: {tool.required_capabilities.join(", ") || "-"} · scope: {tool.data_scope} ·
                read_only: {tool.read_only ? "yes" : "no"}
              </p>
              <pre>{truncate(redactSensitive(tool.input_schema), 1200)}</pre>
            </details>
          ))}
          <p className="note">{info.note} 前端不直接执行 MCP，也不伪造 MCP 调用。</p>
        </>
      )}
    </section>
  );
}
