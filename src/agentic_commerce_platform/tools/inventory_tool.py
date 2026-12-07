"""Tool adapter for authoritative inventory lookup."""

from __future__ import annotations

from agentic_commerce_platform.domain.ports import InventoryRepository
from agentic_commerce_platform.tools.models import (
    BaseTool,
    CheckInventoryInput,
    CheckInventoryOutput,
    ToolDefinition,
)

__all__ = ["InventoryQueryTool"]


class InventoryQueryTool(BaseTool):
    """Look up one product's inventory without mutating it."""

    definition = ToolDefinition(
        name="check_inventory",
        description=(
            "Look up authoritative stock for one product ID. Missing inventory "
            "is returned as found=false and is never treated as in stock."
        ),
        input_model=CheckInventoryInput,
        output_model=CheckInventoryOutput,
        allowed_agents=frozenset(
            {"recommendation_agent", "inventory_agent", "mcp_client"}
        ),
        required_capabilities=frozenset({"inventory:read"}),
        read_only=True,
        data_scope="public",
        max_calls=2,
        timeout_seconds=3.0,
        max_retries=1,
    )

    def __init__(
        self,
        inventory_repository: InventoryRepository,
        *,
        low_stock_threshold: int = 3,
    ) -> None:
        """Inject the inventory source and low-stock policy."""
        self._inventory_repository = inventory_repository
        self._low_stock_threshold = low_stock_threshold

    async def run(self, payload: CheckInventoryInput) -> CheckInventoryOutput:
        """Return explicit found/missing state and availability flags."""
        stock = self._inventory_repository.get_stock(payload.product_id)
        warnings = ["inventory_record_missing"] if stock is None else []
        return CheckInventoryOutput(
            product_id=payload.product_id,
            found=stock is not None,
            stock=stock,
            available=stock is not None and stock > 0,
            low_stock=stock is not None and 0 <= stock <= self._low_stock_threshold,
            low_stock_threshold=self._low_stock_threshold,
            source=self._inventory_repository.source.value,
            warnings=warnings,
        )
