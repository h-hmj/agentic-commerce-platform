import type { HealthResponse } from "../api/types";
import { Badge } from "./Badge";

export function HealthPanel({ health }: { health: HealthResponse | null }) {
  if (!health) return <section className="panel muted">尚未连接后端。</section>;
  const mock = health.llm_provider === "mock";
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>系统状态</h2>
        <Badge tone={health.status === "healthy" ? "good" : "bad"}>
          API {health.status}
        </Badge>
      </div>
      <div className="stat-grid">
        <div><span>LLM</span><strong>{health.llm_provider}</strong></div>
        <div><span>Mock</span><strong>{mock ? "是" : "否"}</strong></div>
        <div><span>Database</span><strong>{health.database_configured ? "configured" : "demo"}</strong></div>
        <div><span>Redis</span><strong>{health.redis_configured ? "enabled" : "disabled"}</strong></div>
        <div><span>MCP</span><strong>{health.mcp_enabled ? "enabled" : "disabled"}</strong></div>
        <div><span>HITL</span><strong>{health.hitl_enabled ? "enabled" : "disabled"}</strong></div>
        <div><span>Trace</span><strong>{health.trace_store_status}</strong></div>
        <div><span>Evaluation</span><strong>{health.evaluation_enabled ? "enabled" : "disabled"}</strong></div>
      </div>
      <p className="note">默认 Mock、演示数据；不展示密钥或完整配置对象。</p>
    </section>
  );
}
