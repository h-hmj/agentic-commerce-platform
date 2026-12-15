import type { Product, ProductExplanation } from "../api/types";
import { ProductCard } from "./ProductCard";

export function ProductList({
  products,
  explanations,
  selectedIds = [],
  onToggleCompare,
}: {
  products: Product[];
  explanations: Record<string, ProductExplanation>;
  selectedIds?: string[];
  onToggleCompare?: (productId: string) => void;
}) {
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>推荐商品</h2>
        <span className="note">共 {products.length} 件 · 可勾选最多 3 件对比</span>
      </div>
      {products.length === 0 ? (
        <div className="alert alert-warn">后端返回空商品列表；这不是推荐成功。</div>
      ) : (
        <div className="product-grid">
          {products.map((product) => (
            <ProductCard
              key={product.product_id}
              product={product}
              explanation={explanations[product.product_id]}
              comparable={Boolean(onToggleCompare)}
              selected={selectedIds.includes(product.product_id)}
              onToggleCompare={onToggleCompare}
            />
          ))}
        </div>
      )}
    </section>
  );
}
