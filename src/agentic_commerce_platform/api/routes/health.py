"""Liveness/readiness-style health endpoint for phase one."""

from __future__ import annotations

from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field

from agentic_commerce_platform.api.dependencies import get_app_settings
from agentic_commerce_platform.settings import Settings

__all__ = ["HealthResponse", "router"]

router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    """Public health-check payload."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["healthy"] = Field(description="Current health status.")
    app_name: str = Field(description="Configured application name.")
    version: str = Field(description="Configured application version.")
    environment: str = Field(description="Current runtime environment.")
    llm_provider: str = Field(default="mock", description="Configured LLM provider.")
    llm_configured: bool = Field(
        default=True,
        description="Whether the configured provider has required settings.",
    )
    redis_configured: bool = Field(
        default=False,
        description="Whether Redis memory is enabled; no connection probe is made.",
    )
    database_configured: bool = Field(
        default=True,
        description="Whether a database URL is configured; no connection probe is made.",
    )
    vector_store_type: Literal["local", "qdrant"] = Field(
        default="local",
        description="Configured vector store; health does not probe Qdrant.",
    )
    trace_store_status: Literal["memory"] = Field(
        default="memory",
        description="Execution traces are bounded in-process storage.",
    )
    security_enabled: bool = Field(
        default=True,
        description="Whether baseline prompt-risk checks are enabled.",
    )
    evaluation_enabled: bool = Field(
        default=True,
        description="Whether the offline evaluation module is enabled.",
    )
    mcp_enabled: bool = Field(
        default=False,
        description="Whether the optional MCP server is enabled.",
    )
    mcp_transport: Literal["stdio", "streamable-http"] = Field(
        default="stdio",
        description="Configured MCP transport.",
    )
    hitl_enabled: bool = Field(
        default=True,
        description="Whether the minimal human approval gate is enabled.",
    )
    explanation_enabled: bool = Field(
        default=True,
        description="Whether rule-grounded recommendation explanations are enabled.",
    )
    risk_assessment_enabled: bool = Field(
        default=True,
        description="Whether structured risk assessment is enabled.",
    )


@router.get(
    "/health",
    response_model=HealthResponse,
    summary="Check application health",
)
async def health(
    settings: Annotated[Settings, Depends(get_app_settings)],
) -> HealthResponse:
    """Return process health and non-secret configuration visibility.

    This endpoint intentionally does not probe databases, caches, or LLM
    providers. It reports configuration state only, so health checks never make
    network calls or expose credentials.
    """
    llm_configured = settings.llm_provider == "mock" or (
        bool(settings.llm_api_key.get_secret_value().strip())
        and settings.llm_base_url is not None
        and settings.llm_model.strip() != "mock-llm-v1"
    )
    return HealthResponse(
        status="healthy",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env.value,
        llm_provider=settings.llm_provider,
        llm_configured=llm_configured,
        redis_configured=settings.redis_enabled,
        database_configured=bool(settings.database_url),
        vector_store_type=settings.vector_store_type,
        security_enabled=settings.security_check_enabled,
        evaluation_enabled=settings.evaluation_enabled,
        mcp_enabled=settings.mcp_enabled,
        mcp_transport=settings.mcp_transport,
        hitl_enabled=settings.hitl_enabled,
        explanation_enabled=settings.explanation_enabled,
        risk_assessment_enabled=settings.risk_assessment_enabled,
    )
