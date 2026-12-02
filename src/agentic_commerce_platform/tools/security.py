"""Server-side tool policy and per-request failure budget."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel

from agentic_commerce_platform.domain.security_models import AgentSecurityContext
from agentic_commerce_platform.tools.models import ToolDefinition, ToolErrorCode

__all__ = [
    "FailureBudget",
    "ToolCallPolicy",
    "ToolCapabilityError",
    "ToolPolicyError",
    "ToolUserScopeError",
]





class ToolPolicyError(PermissionError):
    """Base error for denied tool policy checks."""

    code = ToolErrorCode.PERMISSION_DENIED

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class ToolCapabilityError(ToolPolicyError):
    """Raised when the agent lacks a required server-side capability."""

    code = ToolErrorCode.CAPABILITY_DENIED


class ToolUserScopeError(ToolPolicyError):
    """Raised when a tool tries to access another user's data."""

    code = ToolErrorCode.USER_SCOPE_DENIED


class ToolCallPolicy:
    """Enforce capabilities, data scope, and read-only server-side policy."""

    def validate(
        self,
        definition: ToolDefinition,
        payload: BaseModel,
        context: AgentSecurityContext,
    ) -> None:
        """Raise a structured policy error without revealing user existence."""
        missing = definition.required_capabilities - context.capabilities
        if missing:
            raise ToolCapabilityError(
                f"Agent {context.agent_name!r} lacks required capability."
            )

        if definition.data_scope == "admin" and not context.is_admin:
            raise ToolUserScopeError("Administrator scope is required for this tool.")

        if definition.data_scope == "current_user":
            payload_user = getattr(payload, "user_id", None)
            if not context.is_admin and (
                context.user_id is None or payload_user != context.user_id
            ):
                raise ToolUserScopeError(
                    "Tool user scope is restricted to the current user."
                )


@dataclass
class FailureBudget:
    """Simple per-agent/per-request failure budget for fast failure.

    This is deliberately not a distributed circuit breaker. A successful call
    resets consecutive failures; once the budget opens, later calls in the same
    request fail fast without touching the tool.
    """

    max_failures: int = 1
    failures: int = 0

    def __post_init__(self) -> None:
        if self.max_failures <= 0:
            raise ValueError("max_failures must be positive")

    @property
    def is_open(self) -> bool:
        """Whether the request should fail fast."""
        return self.failures >= self.max_failures

    def record_failure(self) -> None:
        """Record a failed tool/request attempt."""
        self.failures += 1

    def record_success(self) -> None:
        """Reset consecutive failures after a success."""
        self.failures = 0

    def snapshot(self) -> dict[str, Any]:
        """Return a trace-safe state summary."""
        return {"max_failures": self.max_failures, "failures": self.failures}
