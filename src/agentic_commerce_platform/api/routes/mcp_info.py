"""Read-only metadata endpoint for the demo frontend.

This endpoint does not invoke MCP tools and does not expose MCP transport
credentials. It only reports the server-side tool registry metadata used by the
standalone FastMCP server.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request
from pydantic import Field

from agentic_commerce_platform.api.dependencies import get_app_settings
from agentic_commerce_platform.domain.models import PlatformModel
from agentic_commerce_platform.settings import Settings
from agentic_commerce_platform.tools.registry import ToolRegistry

__all__ = ["MCPInfoResponse", "router"]

router = APIRouter(tags=["mcp"])


class MCPToolInfo(PlatformModel):
    """Safe tool metadata for display; no secrets are included."""

    name: str
    description: str
    input_schema: dict[str, Any] = Field(default_factory=dict)
    required_capabilities: list[str] = Field(default_factory=list)
    data_scope: str
    read_only: bool


class MCPInfoResponse(PlatformModel):
    """MCP configuration and tool metadata, not a live MCP call."""

    enabled: bool
    transport: str
    user_id: str
    tools: list[MCPToolInfo] = Field(default_factory=list)
    note: str = "MCP tools are executed by the standalone MCP server, not this API."


@router.get("/mcp/info", response_model=MCPInfoResponse, summary="Get MCP demo metadata")
async def mcp_info(
    request: Request,
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> MCPInfoResponse:
    """Return MCP tool metadata from the injected registry."""
    resources = getattr(request.app.state, "phase4_resources", None)
    registry = getattr(resources, "tool_registry", None)
    if not isinstance(registry, ToolRegistry):
        raise RuntimeError("ToolRegistry is not configured.")
    tools = [
        MCPToolInfo(
            name=tool.definition.name,
            description=tool.definition.description,
            input_schema=tool.definition.input_model.model_json_schema(),
            required_capabilities=sorted(tool.definition.required_capabilities),
            data_scope=tool.definition.data_scope,
            read_only=tool.definition.read_only,
        )
        for tool in registry.for_agent("mcp_client")
    ]
    return MCPInfoResponse(
        enabled=settings.mcp_enabled,
        transport=settings.mcp_transport,
        user_id=settings.mcp_user_id,
        tools=tools,
    )
