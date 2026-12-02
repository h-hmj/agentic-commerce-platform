"""Structured tool definitions, registry, executor, and concrete tools."""

from agentic_commerce_platform.tools.catalog_tool import CatalogSearchTool
from agentic_commerce_platform.tools.executor import ToolExecutor
from agentic_commerce_platform.tools.factory import (
    build_default_tool_registry,
    build_tool_executor,
)
from agentic_commerce_platform.tools.inventory_tool import InventoryQueryTool
from agentic_commerce_platform.tools.models import (
    BaseTool,
    CheckInventoryInput,
    CheckInventoryOutput,
    GetUserProfileInput,
    GetUserProfileOutput,
    SearchCatalogInput,
    SearchCatalogOutput,
    ToolCallBudget,
    ToolDefinition,
    ToolErrorCode,
    ToolExecutionResult,
)
from agentic_commerce_platform.tools.profile_tool import UserProfileQueryTool
from agentic_commerce_platform.tools.registry import (
    ToolNotFoundError,
    ToolPermissionError,
    ToolRegistry,
)
from agentic_commerce_platform.tools.security import (
    FailureBudget,
    ToolCallPolicy,
    ToolCapabilityError,
    ToolPolicyError,
    ToolUserScopeError,
)

__all__ = [
    "BaseTool",
    "CatalogSearchTool",
    "CheckInventoryInput",
    "CheckInventoryOutput",
    "FailureBudget",
    "GetUserProfileInput",
    "GetUserProfileOutput",
    "InventoryQueryTool",
    "SearchCatalogInput",
    "SearchCatalogOutput",
    "ToolCallBudget",
    "ToolCallPolicy",
    "ToolCapabilityError",
    "ToolDefinition",
    "ToolErrorCode",
    "ToolExecutionResult",
    "ToolExecutor",
    "ToolNotFoundError",
    "ToolPermissionError",
    "ToolPolicyError",
    "ToolRegistry",
    "ToolUserScopeError",
    "UserProfileQueryTool",
    "build_default_tool_registry",
    "build_tool_executor",
]
