import type { RiskAssessment } from "../api/types";
import { riskLabel, sourceLabel } from "../format";

export function RiskPanel({ risk }: { risk?: RiskAssessment | null }) {
  if (!risk) {
    return <section className="panel muted">后端没有返回 risk_assessment；前端不推断风险等级。</section>;
  }
  const tone = risk.level === "high" || risk.level === "critical" ? "risk-high" : risk.level === "medium" ? "risk-medium" : "risk-low";
  return (
    <section className={`panel risk-panel ${tone}`}>
      <div className="panel-heading">
        <h2>风险评估</h2>
        <strong>{riskLabel(risk.level)}</strong>
      </div>
      <div className="stat-grid">
        <div><span>风险等级</span><strong>{riskLabel(risk.level)}</strong></div>
        <div><span>是否需要审批</span><strong>{risk.requires_approval ? "是" : "否"}</strong></div>
        <div><span>数据来源</span><strong>{sourceLabel(risk.data_source)}</strong></div>
        <div><span>审批编号</span><strong>{risk.approval_id ?? "-"}</strong></div>
      </div>
      <p>风险代码：{risk.risk_codes.join("，") || "-"}</p>
      {risk.warnings.length > 0 && <p className="warn-text">提示：{risk.warnings.join("，")}</p>}
      <p className="note">规则型风险提示，不是专业风控模型。</p>
    </section>
  );
}
