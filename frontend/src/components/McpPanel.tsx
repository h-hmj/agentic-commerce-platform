import type { McpInfo } from "../api/types";
import { redactSensitive, transportLabel, truncate } from "../format";

export function McpPanel({ info }: { info: McpInfo | null }) {
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>MCP 服务信息</h2>
        <span className="note">{info ? (info.enabled ? "已启用" : "未启用") : "尚未加载"}</span>
      </div>
      {!info ? (
        <p className="muted">尚未从后端读取 MCP 工具信息。</p>
      ) : (
        <>
          <div className="stat-grid">
            <div><span>通信方式</span><strong>{transportLabel(info.transport)}</strong></div>
            <div><span>当前用户</span><strong>{info.user_id}</strong></div>
            <div><span>工具数量</span><strong>{info.tools.length}</strong></div>
          </div>
          {info.tools.map((tool) => (
            <details key={tool.name}>
              <summary>{tool.name}</summary>
              <p>{tool.description}</p>
              <p className="note">
                所需权限：{tool.required_capabilities.join("，") || "-"} · 数据范围：{tool.data_scope} ·
                是否只读：{tool.read_only ? "是" : "否"}
              </p>
              <p className="note">输入参数结构</p>
              <pre>{truncate(redactSensitive(tool.input_schema), 1200)}</pre>
            </details>
          ))}
          <p className="note">{info.note} 前端不直接执行 MCP，也不伪造 MCP 调用。</p>
        </>
      )}
    </section>
  );
}
