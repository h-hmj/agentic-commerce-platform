import type { MarketingCopy, Product } from "../api/types";
import { Badge } from "./Badge";

function styleLabel(style: string): string {
  return (
    {
      welcome: "新客欢迎",
      value: "实惠价值",
      premium: "品质精选",
      active: "活跃推荐",
      recall: "召回提示",
    }[style] ?? style
  );
}

function providerLabel(provider: string): string {
  return (
    {
      rule_based: "规则模板",
      mock: "LLM 安全开场语",
    }[provider] ?? provider
  );
}

export function MarketingPanel({
  copies,
  products,
}: {
  copies: MarketingCopy[];
  products: Product[];
}) {
  const productNames = new Map(products.map((product) => [product.product_id, product.name]));
  return (
    <section className="panel marketing-panel">
      <div className="panel-heading">
        <h2>营销文案</h2>
        <span className="note">共 {copies.length} 条 · MarketingAgent 输出</span>
      </div>
      <p className="note">
        营销文案用于介绍商品，不是推荐解释；商品事实来自规则模板，LLM 只能选择白名单中的安全开场语。
      </p>
      {copies.length === 0 ? (
        <div className="alert alert-warn">
          本次没有营销文案。若工作流为部分成功，通常表示 MarketingAgent 失败或被降级，商品和推荐解释仍可使用。
        </div>
      ) : (
        <div className="marketing-list">
          {copies.map((item) => (
            <article className="marketing-item" key={item.product_id}>
              <div className="marketing-item-head">
                <strong>{productNames.get(item.product_id) ?? item.product_id}</strong>
                <div className="button-row">
                  <Badge tone={item.compliance_passed ? "good" : "bad"}>
                    {item.compliance_passed ? "合规检查通过" : "存在风险词"}
                  </Badge>
                  <span className="badge badge-neutral">{styleLabel(item.style)}</span>
                </div>
              </div>
              <p className="marketing-copy">{item.copy}</p>
              <p className="note">
                商品编号：{item.product_id} · 文案来源：{providerLabel(item.provider)}
              </p>
              {item.warnings.length > 0 && (
                <p className="danger-text">警告：{item.warnings.join("，")}</p>
              )}
            </article>
          ))}
        </div>
      )}
    </section>
  );
}
