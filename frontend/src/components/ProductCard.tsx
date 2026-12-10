import type { Product, ProductExplanation } from "../api/types";
import { money, sourceLabel } from "../format";

export function ProductCard({
  product,
  explanation,
}: {
  product: Product;
  explanation?: ProductExplanation;
}) {
  const available = product.stock > 0;
  return (
    <article className="product-card">
      <div className="product-card-head">
        <div>
          <h3>{product.name}</h3>
          <code>商品编号：{product.product_id}</code>
        </div>
        <strong>{money(product.price)}</strong>
      </div>
      <div className="product-meta">
        <span>{product.category}</span>
        <span>库存 {product.stock}</span>
        <span>{available ? "有货" : "缺货"}</span>
        {product.stock > 0 && product.stock <= 3 && <span className="warn-text">低库存</span>}
      </div>
      <div className="tags">
        {product.tags.map((tag) => <span key={tag}>{tag}</span>)}
      </div>
      {explanation && (
        <div className="explanation">
          <p className="note">规则型推荐解释，不是 LLM 自由生成的事实。</p>
          <ul>
            {explanation.reasons.map((reason) => <li key={reason}>{reason}</li>)}
          </ul>
          <p>{explanation.price_reason}</p>
          <p>{explanation.inventory_reason}</p>
          <p className="note">
            检索来源：{sourceLabel(explanation.retrieval_source)} · 规则版本：{explanation.rule_version} ·
            解释来源：{sourceLabel(explanation.explanation_source)}
          </p>
        </div>
      )}
    </article>
  );
}
