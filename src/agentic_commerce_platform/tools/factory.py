"""Explicit construction of the phase 4.5 default tool set."""

from __future__ import annotations

from agentic_commerce_platform.domain.ports import (
    CatalogRepository,
    InventoryRepository,
    ProfileQueryPort,
    RetrievalPort,
    UserRepository,
)
from agentic_commerce_platform.infrastructure.observability.trace_recorder import (
    TraceRecorder,
)
from agentic_commerce_platform.infrastructure.security.checker import (
    InputSafetyChecker,
)
from agentic_commerce_platform.tools.catalog_tool import CatalogSearchTool
from agentic_commerce_platform.tools.executor import ToolExecutor
from agentic_commerce_platform.tools.inventory_tool import InventoryQueryTool
from agentic_commerce_platform.tools.profile_tool import UserProfileQueryTool
from agentic_commerce_platform.tools.registry import ToolRegistry

__all__ = ["build_default_tool_registry", "build_tool_executor"]


def build_default_tool_registry(
    *,
    catalog_repository: CatalogRepository,
    inventory_repository: InventoryRepository,
    profile_service: ProfileQueryPort,
    retrieval_service: RetrievalPort | None = None,
    user_repository: UserRepository | None = None,
    security_checker: InputSafetyChecker | None = None,
) -> ToolRegistry:
    """Register exactly the tools available in this phase."""
    registry = ToolRegistry()
    registry.register(
        CatalogSearchTool(
            catalog_repository,
            retrieval_service=retrieval_service,
            inventory_repository=inventory_repository,
            security_checker=security_checker,
        )
    )
    registry.register(InventoryQueryTool(inventory_repository))
    registry.register(
        UserProfileQueryTool(
            profile_service,
            user_repository=user_repository,
        )
    )
    return registry


def build_tool_executor(
    registry: ToolRegistry,
    *,
    trace_recorder: TraceRecorder | None = None,
    max_retries: int = 0,
    timeout_seconds: float = 5.0,
) -> ToolExecutor:
    """Build an executor around the explicit registry and reliability policy."""
    return ToolExecutor(
        registry,
        trace_recorder=trace_recorder,
        max_retries=max_retries,
        timeout_seconds=timeout_seconds,
    )
