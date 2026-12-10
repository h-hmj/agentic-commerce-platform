import type { ProductExplanation } from "../api/types";
import { sourceLabel } from "../format";

export function ExplanationPanel({ explanations }: { explanations: Record<string, ProductExplanation> }) {
  const entries = Object.values(explanations);
  return (
    <section className="panel">
      <h2>推荐解释</h2>
      <p className="note">规则型解释：来自画像、商品、检索来源和规则命中。</p>
      {entries.length === 0 ? (
        <p className="muted">没有解释字段；商品列表和风险信息仍以 API 返回为准。</p>
      ) : (
        <details>
          <summary>查看 {entries.length} 条结构化解释</summary>
          {entries.map((item) => (
            <div className="explanation-block" key={item.product_id}>
              <h4>商品编号：{item.product_id}</h4>
              <p>匹配的用户标签：{item.matched_profile_tags.join("，") || "-"}</p>
              <p>匹配的商品标签：{item.matched_product_tags.join("，") || "-"}</p>
              <p>价格说明：{item.price_reason}</p>
              <p>库存说明：{item.inventory_reason}</p>
              <p className="note">规则版本：{item.rule_version} · 解释来源：{sourceLabel(item.explanation_source)}</p>
            </div>
          ))}
        </details>
      )}
    </section>
  );
}
