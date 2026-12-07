"""Tool adapter for catalog search; delegates to repositories/RAG."""

from __future__ import annotations

from agentic_commerce_platform.domain.models import Product
from agentic_commerce_platform.domain.ports import (
    CatalogRepository,
    InventoryRepository,
    RetrievalPort,
)
from agentic_commerce_platform.infrastructure.security.checker import (
    InputSafetyChecker,
)
from agentic_commerce_platform.tools.models import (
    BaseTool,
    SearchCatalogInput,
    SearchCatalogOutput,
    ToolDefinition,
)

__all__ = ["CatalogSearchTool"]


class CatalogSearchTool(BaseTool):
    """Search existing catalog data with optional RAG and stock filtering."""

    definition = ToolDefinition(
        name="search_catalog",
        description=(
            "Search the real product catalog by query, category, price, and "
            "availability. Returns validated Product records; it never invents "
            "products or inventory."
        ),
        input_model=SearchCatalogInput,
        output_model=SearchCatalogOutput,
        allowed_agents=frozenset(
            {"catalog_agent", "recommendation_agent", "mcp_client"}
        ),
        required_capabilities=frozenset({"catalog:read"}),
        read_only=True,
        data_scope="public",
        max_calls=2,
        timeout_seconds=8.0,
        max_retries=1,
    )

    def __init__(
        self,
        catalog_repository: CatalogRepository,
        *,
        retrieval_service: RetrievalPort | None = None,
        inventory_repository: InventoryRepository | None = None,
        low_stock_threshold: int = 3,
        security_checker: InputSafetyChecker | None = None,
    ) -> None:
        """Inject existing data ports; no hidden repository is created."""
        self._catalog_repository = catalog_repository
        self._retrieval_service = retrieval_service
        self._inventory_repository = inventory_repository
        self._low_stock_threshold = low_stock_threshold
        self._security_checker = security_checker

    async def run(self, payload: SearchCatalogInput) -> SearchCatalogOutput:
        """Execute vector/keyword recall, then enforce structured filters."""
        warnings: list[str] = []
        retrieval_scores: dict[str, float] = {}
        retrieval_source: str | None = None
        products: list[Product] = []

        if payload.query.strip() and self._retrieval_service is not None:
            try:
                retrieval = self._retrieval_service.search(
                    payload.query,
                    category=payload.category,
                    min_price=payload.min_price,
                    max_price=payload.max_price,
                    top_k=payload.limit,
                    include_out_of_stock=not payload.in_stock_only,
                )
                products = [candidate.product for candidate in retrieval.candidates]
                warnings.extend(retrieval.warnings)
                retrieval_source = retrieval.retrieval_source
                retrieval_scores = {
                    candidate.product.product_id: candidate.score
                    for candidate in retrieval.candidates
                }
            except Exception:
                warnings.append("retrieval_failed")

        if not products:
            products = self._catalog_repository.search(
                query=payload.query,
                category=payload.category,
                min_price=payload.min_price,
                max_price=payload.max_price,
                active_only=True,
            )
            if retrieval_source is None:
                retrieval_source = self._catalog_repository.source.value

        products = self._apply_stock_filter(products, payload.in_stock_only)
        products = products[: payload.limit]
        if self._security_checker is not None:
            untrusted_texts = [
                " | ".join(
                    [
                        product.name,
                        product.description or "",
                        " ".join(product.tags),
                    ]
                )
                for product in products
            ]
            decision = self._security_checker.check_many(
                untrusted_texts,
                source="catalog_result",
            )
            if decision.risk_level.value in {"high", "critical"}:
                warnings.append("untrusted_catalog_content")
            warnings.extend(decision.warnings)
        return SearchCatalogOutput(
            products=products,
            matched_count=len(products),
            source=self._catalog_repository.source,
            retrieval_source=retrieval_source,
            retrieval_scores=retrieval_scores,
            warnings=warnings,
        )

    def _apply_stock_filter(
        self,
        products: list[Product],
        in_stock_only: bool,
    ) -> list[Product]:
        """Apply inventory truth and never assume missing stock is available."""
        if not in_stock_only:
            return products
        if self._inventory_repository is None:
            return [product for product in products if product.stock > 0]

        levels = self._inventory_repository.get_stock_levels(
            [product.product_id for product in products]
        )
        available: list[Product] = []
        for product in products:
            stock = levels.get(product.product_id)
            if stock is None or stock <= 0:
                continue
            available.append(product.model_copy(update={"stock": stock}))
        return available
