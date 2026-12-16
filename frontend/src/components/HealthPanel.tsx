import type { HealthResponse } from "../api/types";
import { providerLabel } from "../format";
import { Badge } from "./Badge";

export function HealthPanel({ health }: { health: HealthResponse | null }) {
  if (!health) return <section className="panel muted">尚未连接后端。</section>;
  const mock = health.llm_provider === "mock";
  const yesNo = (value: boolean) => (value ? "已启用" : "未启用");
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>系统状态</h2>
        <Badge tone={health.status === "healthy" ? "good" : "bad"}>
          {health.status === "healthy" ? "接口正常" : `接口${health.status}`}
        </Badge>
      </div>
      <div className="stat-grid">
        <div><span>大模型提供方（LLM）</span><strong>{providerLabel(health.llm_provider)}</strong></div>
        <div><span>是否使用模拟模型（Mock）</span><strong>{mock ? "是" : "否"}</strong></div>
        <div><span>数据库</span><strong>{health.database_configured ? "已配置" : "演示模式"}</strong></div>
        <div><span>向量存储</span><strong>{health.vector_store_type === "qdrant" ? "Qdrant" : "本地 SQLite / 内存"}</strong></div>
        <div><span>Redis 缓存</span><strong>{yesNo(health.redis_configured)}</strong></div>
        <div><span>MCP 服务</span><strong>{yesNo(health.mcp_enabled)}</strong></div>
        <div><span>人工审批（HITL）</span><strong>{yesNo(health.hitl_enabled)}</strong></div>
        <div><span>执行轨迹存储（Trace）</span><strong>{health.trace_store_status === "memory" ? "内存存储" : health.trace_store_status}</strong></div>
        <div><span>自动评估</span><strong>{yesNo(health.evaluation_enabled)}</strong></div>
      </div>
      <p className="note">支持 Mock 离线模式；当前状态以健康检查结果为准；页面不展示密钥或完整配置。</p>
    </section>
  );
}
