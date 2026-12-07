"""Security decisions and server-side agent security contexts."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import Field

from agentic_commerce_platform.domain.models import PlatformModel

__all__ = [
    "AgentSecurityContext",
    "PromptRiskLevel",
    "SecurityDecision",
    "SecurityEvent",
]

DEFAULT_AGENT_CAPABILITIES: dict[str, frozenset[str]] = {
    "catalog_agent": frozenset({"catalog:read"}),
    "recommendation_agent": frozenset(
        {"catalog:read", "inventory:read", "profile:read"}
    ),
    "inventory_agent": frozenset({"inventory:read"}),
    "user_profile_agent": frozenset({"profile:read"}),
    "marketing_agent": frozenset(),
    "mcp_client": frozenset({"catalog:read", "inventory:read", "profile:read"}),
}


class PromptRiskLevel(StrEnum):
    """Coarse risk levels for untrusted text."""

    NONE = "none"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


_RISK_ORDER = {
    PromptRiskLevel.NONE: 0,
    PromptRiskLevel.LOW: 1,
    PromptRiskLevel.MEDIUM: 2,
    PromptRiskLevel.HIGH: 3,
    PromptRiskLevel.CRITICAL: 4,
}


def risk_rank(level: PromptRiskLevel) -> int:
    """Return a comparable rank for a risk level."""
    return _RISK_ORDER[level]


class SecurityEvent(PlatformModel):
    """One bounded security observation attached to an execution trace."""

    event_type: str = Field(min_length=1, max_length=64)
    risk_level: PromptRiskLevel = PromptRiskLevel.NONE
    categories: list[str] = Field(default_factory=list, max_length=10)
    message: str = Field(default="", max_length=300)
    source: str = Field(default="unknown", max_length=64)
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    metadata: dict[str, Any] = Field(default_factory=dict)


class SecurityDecision(PlatformModel):
    """Result of checking one untrusted text or a group of texts."""

    risk_level: PromptRiskLevel = PromptRiskLevel.NONE
    tool_calls_allowed: bool = True
    blocked: bool = False
    categories: list[str] = Field(default_factory=list, max_length=20)
    reasons: list[str] = Field(default_factory=list, max_length=20)
    warnings: list[str] = Field(default_factory=list, max_length=20)
    source: str = Field(default="user_query", max_length=64)
    mode: Literal["warn", "block"] = "block"


class AgentSecurityContext(PlatformModel):
    """Server-derived identity, capabilities, and user scope for one agent run.

    ``agent_name`` is supplied by the application, never by user input. The
    capabilities mapping is the server-side minimum-privilege allowlist.
    """

    agent_name: str = Field(min_length=1, max_length=100)
    user_id: str | None = Field(default=None, max_length=128)
    capabilities: frozenset[str] = Field(default_factory=frozenset)
    is_admin: bool = False
    request_id: str | None = Field(default=None, max_length=128)

    @classmethod
    def for_agent(
        cls,
        agent_name: str,
        *,
        user_id: str | None = None,
        request_id: str | None = None,
    ) -> AgentSecurityContext:
        """Build a context using the fixed server-side capability map."""
        return cls(
            agent_name=agent_name,
            user_id=user_id,
            capabilities=DEFAULT_AGENT_CAPABILITIES.get(agent_name, frozenset()),
            request_id=request_id,
        )
