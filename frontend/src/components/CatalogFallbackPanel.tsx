import type { Product } from "../api/types";
import { ProductCard } from "./ProductCard";

export function CatalogFallbackPanel({ products }: { products: Product[] }) {
  if (products.length === 0) return null;
  return (
    <section className="panel fallback-panel">
      <div className="panel-heading">
        <h2>没有完全匹配？看看目录里的其他商品</h2>
        <span className="note">共 {products.length} 件</span>
      </div>
      <p className="alert alert-warn">
        这些商品来自目录浏览，<strong>不是本次工作流的推荐结果</strong>，也没有对应的推荐解释或风险结论。
      </p>
      <div className="product-grid">
        {products.map((product) => (
          <ProductCard key={product.product_id} product={product} />
        ))}
      </div>
      <p className="note">目录浏览使用了类目和价格范围；推荐主流程仍然使用后端原有接口。</p>
    </section>
  );
}
