import type { Product, ProductExplanation } from "../api/types";
import { ProductCard } from "./ProductCard";

export function ProductList({
  products,
  explanations,
}: {
  products: Product[];
  explanations: Record<string, ProductExplanation>;
}) {
  return (
    <section className="panel">
      <div className="panel-heading">
        <h2>推荐商品</h2>
        <span className="note">{products.length} items</span>
      </div>
      {products.length === 0 ? (
        <div className="alert alert-warn">后端返回空商品列表；这不是推荐成功。</div>
      ) : (
        <div className="product-grid">
          {products.map((product) => (
            <ProductCard key={product.product_id} product={product} explanation={explanations[product.product_id]} />
          ))}
        </div>
      )}
    </section>
  );
}
