"""Standalone MCP stdio/streamable-HTTP server.

This is a real MCP server built with the official Python SDK. Its tools are
thin adapters over the existing ToolRegistry/ToolExecutor and repositories; it
does not own a second catalog or a hidden agent/repository graph.

Run:
    python -m agentic_commerce_platform.mcp_server

Default MCP_ENABLED is false; set MCP_ENABLED=true explicitly. The stdio
transport is intended for a local MCP client. streamable-http is a demo bind,
not a production MCP cluster.
"""

from __future__ import annotations

import logging
from typing import Annotated, Any
from uuid import uuid4

from mcp.server.fastmcp import FastMCP
from pydantic import Field

from agentic_commerce_platform.api.composition import (
    Phase4Resources,
    build_phase4_resources,
)
from agentic_commerce_platform.domain.errors import ConfigurationError
from agentic_commerce_platform.domain.models import PlatformModel
from agentic_commerce_platform.domain.security_models import AgentSecurityContext
from agentic_commerce_platform.infrastructure.llm import build_llm_provider
from agentic_commerce_platform.infrastructure.security.checker import (
    InputSafetyChecker,
)
from agentic_commerce_platform.settings import Settings, get_settings
from agentic_commerce_platform.tools.models import (
    CheckInventoryInput,
    GetUserProfileInput,
    SearchCatalogInput,
    ToolCallBudget,
)
from agentic_commerce_platform.tools.security import FailureBudget

__all__ = ["MCPToolResponse", "build_mcp_server", "main"]

logger = logging.getLogger(__name__)


class MCPToolResponse(PlatformModel):
    """Stable MCP tool envelope; errors never expose stack traces."""

    success: bool
    tool_name: str = Field(min_length=1, max_length=100)
    request_id: str = Field(min_length=1, max_length=128)
    trace_id: str | None = Field(default=None, max_length=128)
    data: dict[str, Any] | None = None
    data_source: str | None = Field(default=None, max_length=64)
    warnings: list[str] = Field(default_factory=list, max_length=20)
    error_code: str | None = Field(default=None, max_length=64)
    error_message: str | None = Field(default=None, max_length=500)


def build_mcp_server(
    settings: Settings | None = None,
    *,
    resources: Phase4Resources | None = None,
) -> FastMCP:
    """Create the real FastMCP server with three read-only tools.

    The MCP server has an explicit settings object and explicit Phase4Resources.
    A caller can inject resources for tests; otherwise they are composed once
    from the same application factory used by FastAPI.
    """
    resolved = settings if settings is not None else get_settings()
    if not resolved.mcp_enabled:
        raise ConfigurationError(
            "MCP server is disabled; set MCP_ENABLED=true to start it."
        )
    if resources is None:
        resources = build_phase4_resources(
            resolved,
            build_llm_provider(resolved),
        )
    security = InputSafetyChecker(
        enabled=resolved.security_check_enabled,
        mode=resolved.prompt_risk_mode,
    )
    mcp = FastMCP(
        "agentic-commerce-mcp",
        instructions=(
            "Read-only demo MCP server for catalog, inventory, and the current "
            "demo user's profile. It reuses the platform ToolRegistry, security "
            "checks, and trace recorder. It is not a production MCP cluster."
        ),
        host=resolved.mcp_host,
        port=resolved.mcp_port,
        streamable_http_path="/mcp",
    )

    async def execute(
        tool_name: str,
        payload: Any,
        *,
        input_summary: dict[str, Any],
        security_text: str | None = None,
    ) -> dict[str, Any]:
        request_id = uuid4().hex
        trace = resources.trace_recorder.start_agent(
            agent_name="mcp_client",
            request_id=request_id,
            user_id=resolved.mcp_user_id,
            input_summary=input_summary,
            used_mock_llm=resolved.llm_provider == "mock",
            used_real_llm=resolved.llm_provider != "mock",
            data_source="database" if resolved.use_real_adapters else "in_memory_demo",
        )
        if security_text is not None:
            decision = security.check(security_text, source=f"mcp.{tool_name}")
            if decision.blocked or not decision.tool_calls_allowed:
                resources.trace_recorder.record_security(
                    trace,
                    decision,
                )
                response = MCPToolResponse(
                    success=False,
                    tool_name=tool_name,
                    request_id=request_id,
                    trace_id=trace.trace_id if trace else None,
                    error_code="security_blocked",
                    error_message="MCP request blocked by the input safety policy.",
                    warnings=list(decision.warnings),
                )
                resources.trace_recorder.finish_agent(
                    trace,
                    status="failed",
                    output_summary={"error_code": "security_blocked"},
                    latency_ms=0,
                    error_code="security_blocked",
                )
                return response.model_dump(mode="json")

        context = AgentSecurityContext.for_agent(
            "mcp_client",
            user_id=resolved.mcp_user_id,
            request_id=request_id,
        )
        result = await resources.tool_executor.execute(
            tool_name,
            payload.model_dump(mode="json"),
            agent_name="mcp_client",
            user_id=resolved.mcp_user_id,
            security_context=context,
            trace=trace,
            budget=ToolCallBudget(max_calls=resolved.tool_max_calls),
            failure_budget=FailureBudget(max_failures=1),
        )
        data = result.output or {}
        data_source = str(
            data.get("source")
            or data.get("data_source")
            or ("database" if resolved.use_real_adapters else "in_memory_demo")
        )
        response = MCPToolResponse(
            success=result.success,
            tool_name=tool_name,
            request_id=request_id,
            trace_id=trace.trace_id if trace else None,
            data=data if result.success else None,
            data_source=data_source,
            warnings=list(result.warnings),
            error_code=result.error_code,
            error_message=result.error_message,
        )
        resources.trace_recorder.finish_agent(
            trace,
            status="success" if result.success else "failed",
            output_summary={"tool_name": tool_name, "success": result.success},
            latency_ms=result.latency_ms,
            warnings=result.warnings,
            data_source=data_source,
            error_code=result.error_code,
        )
        return response.model_dump(mode="json")

    @mcp.tool(
        name="search_catalog",
        description=(
            "Search the platform catalog. Read-only, schema-validated, permission "
            "checked, and traced. Does not invent products."
        ),
    )
    async def search_catalog(
        query: Annotated[str, Field(max_length=200)] = "",
        category: Annotated[str | None, Field(max_length=80)] = None,
        limit: Annotated[int, Field(ge=1, le=50)] = 10,
        in_stock_only: bool = True,
    ) -> dict[str, Any]:
        """Search catalog products using the existing ToolExecutor."""
        request = SearchCatalogInput(
            query=query,
            category=category,
            limit=limit,
            in_stock_only=in_stock_only,
        )
        return await execute(
            "search_catalog",
            request,
            input_summary={"query": query, "category": category, "limit": limit},
            security_text=query,
        )

    @mcp.tool(
        name="check_inventory",
        description=(
            "Look up authoritative stock for one product. Missing inventory is "
            "found=false, never treated as in stock."
        ),
    )
    async def check_inventory(
        product_id: Annotated[str, Field(min_length=1, max_length=64)],
    ) -> dict[str, Any]:
        """Check one product's current inventory."""
        request = CheckInventoryInput(product_id=product_id)
        return await execute(
            "check_inventory",
            request,
            input_summary={"product_id": product_id},
        )

    @mcp.tool(
        name="get_user_profile",
        description=(
            "Read the current demo user's profile. The server-side current_user "
            "scope rejects a different user_id without revealing whether it exists."
        ),
    )
    async def get_user_profile(
        user_id: Annotated[str, Field(min_length=1, max_length=128)],
    ) -> dict[str, Any]:
        """Read the configured current MCP user profile only."""
        request = GetUserProfileInput(user_id=user_id)
        return await execute(
            "get_user_profile",
            request,
            input_summary={"user_id": user_id},
        )

    return mcp


def main() -> None:
    """Run the standalone MCP server using the configured transport."""
    settings = get_settings()
    if not settings.mcp_enabled:
        raise SystemExit(
            "MCP is disabled. Set MCP_ENABLED=true before starting the MCP server."
        )
    mcp = build_mcp_server(settings)
    mcp.run(settings.mcp_transport)


if __name__ == "__main__":
    main()
