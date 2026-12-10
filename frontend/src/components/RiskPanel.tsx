import type { RiskAssessment } from "../api/types";
import { riskLabel } from "../format";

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
        <div><span>level</span><strong>{risk.level}</strong></div>
        <div><span>requires_approval</span><strong>{risk.requires_approval ? "是" : "否"}</strong></div>
        <div><span>data_source</span><strong>{risk.data_source}</strong></div>
        <div><span>approval_id</span><strong>{risk.approval_id ?? "-"}</strong></div>
      </div>
      <p>risk_codes: {risk.risk_codes.join(", ") || "-"}</p>
      {risk.warnings.length > 0 && <p className="warn-text">{risk.warnings.join(", ")}</p>}
      <p className="note">规则型风险提示，不是专业风控模型。</p>
    </section>
  );
}
