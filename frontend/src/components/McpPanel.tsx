import type { McpInfo, TraceResponse } from "../api/types";
import { redactSensitive, transportLabel, truncate } from "../format";

export function McpPanel({
  info,
  traces = [],
}: {
  info: McpInfo | null;
  traces?: TraceResponse[];
}) {
  const usage = new Map<string, number>();
  for (const trace of traces) {
    for (const call of trace.tool_calls) {
      usage.set(call.tool_name, (usage.get(call.tool_name) ?? 0) + 1);
    }
  }
  const totalUsage = [...usage.values()].reduce((total, count) => total + count, 0);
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
            <div><span>本轮工具调用</span><strong>{totalUsage} 次</strong></div>
          </div>
          {info.tools.map((tool) => {
            const count = usage.get(tool.name) ?? 0;
            return (
            <details key={tool.name}>
              <summary>
                {tool.name}
                <span className={`usage-tag ${count > 0 ? "usage-used" : ""}`}>
                  {count > 0 ? `本轮调用 ${count} 次` : "本轮未调用"}
                </span>
              </summary>
              <p>{tool.description}</p>
              <p className="note">
                所需权限：{tool.required_capabilities.join("，") || "-"} · 数据范围：{tool.data_scope} ·
                是否只读：{tool.read_only ? "是" : "否"}
              </p>
              <p className="note">输入参数结构</p>
              <pre>{truncate(redactSensitive(tool.input_schema), 1200)}</pre>
            </details>
            );
          })}
          <p className="note">
            “本轮调用”来自后端执行轨迹中的内部工具调用统计，不是 MCP 协议调用次数。
            {info.note} 前端不直接执行 MCP，也不伪造 MCP 调用。
          </p>
        </>
      )}
    </section>
  );
}
