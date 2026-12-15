import type { Product, ProductExplanation } from "../api/types";
import { money, sourceLabel } from "../format";

export function ComparisonPanel({
  products,
  explanations,
  selectedIds,
  onClear,
}: {
  products: Product[];
  explanations: Record<string, ProductExplanation>;
  selectedIds: string[];
  onClear: () => void;
}) {
  if (selectedIds.length === 0) return null;
  const selected = products.filter((product) => selectedIds.includes(product.product_id));
  if (selected.length < 2) {
    return (
      <section className="panel comparison-panel">
        <div className="panel-heading">
          <h2>商品对比</h2>
          <button type="button" onClick={onClear}>清空对比</button>
        </div>
        <p className="note">已选择 1 件，再勾选 1 件商品即可并排对比（最多 3 件）。</p>
      </section>
    );
  }

  const rows: Array<{ label: string; render: (product: Product) => string }> = [
    { label: "价格", render: (product) => money(product.price) },
    { label: "库存", render: (product) => `${product.stock} 件` },
    { label: "类目", render: (product) => product.category },
    { label: "标签", render: (product) => product.tags.join("，") || "-" },
    {
      label: "推荐理由",
      render: (product) =>
        explanations[product.product_id]?.reasons.join("；") || "无解释",
    },
    {
      label: "价格说明",
      render: (product) => explanations[product.product_id]?.price_reason || "-",
    },
    {
      label: "库存说明",
      render: (product) => explanations[product.product_id]?.inventory_reason || "-",
    },
    {
      label: "检索来源 / 分数",
      render: (product) => {
        const explanation = explanations[product.product_id];
        const score = explanation?.retrieval_score;
        return `${sourceLabel(explanation?.retrieval_source)}${
          typeof score === "number" ? ` / ${score.toFixed(3)}` : ""
        }`;
      },
    },
  ];

  return (
    <section className="panel comparison-panel">
      <div className="panel-heading">
        <h2>商品对比</h2>
        <button type="button" onClick={onClear}>清空对比</button>
      </div>
      <div className="comparison-scroll">
        <table className="comparison-table">
          <thead>
            <tr>
              <th>对比项</th>
              {selected.map((product) => (
                <th key={product.product_id}>
                  {product.name}
                  <small>{product.product_id}</small>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => (
              <tr key={row.label}>
                <th scope="row">{row.label}</th>
                {selected.map((product) => (
                  <td key={product.product_id}>{row.render(product)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="note">对比只使用当前后端返回的商品和规则解释，不生成新事实。</p>
    </section>
  );
}
