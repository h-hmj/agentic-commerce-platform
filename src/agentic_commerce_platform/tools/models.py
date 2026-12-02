"""Structured tool contracts, results, and error codes."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from agentic_commerce_platform.domain.agent_models import UserProfileOutput
from agentic_commerce_platform.domain.enums import DataSource
from agentic_commerce_platform.domain.models import PlatformModel, Product

_DANGEROUS_INPUT = re.compile(
    r"(\.\.[/\\]|/etc/|;\s*(rm|curl|wget)\b|\|\s*(sh|bash)\b|"
    r"`|\$\(|<\s*(script|iframe)\b|os\.system|subprocess)",
    re.IGNORECASE,
)
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")


def _validate_safe_text(value: str, field_name: str) -> str:
    """Reject obvious path/shell/markup injection in structured arguments."""
    if _DANGEROUS_INPUT.search(value):
        raise ValueError(f"{field_name} contains a disallowed path/shell pattern")
    return value


__all__ = [
    "BaseTool",
    "CheckInventoryInput",
    "CheckInventoryOutput",
    "GetUserProfileInput",
    "GetUserProfileOutput",
    "SearchCatalogInput",
    "SearchCatalogOutput",
    "ToolCallBudget",
    "ToolDefinition",
    "ToolErrorCode",
    "ToolExecutionResult",
]


class ToolErrorCode(StrEnum):
    """Stable tool failure codes."""

    NOT_FOUND = "tool_not_found"
    PERMISSION_DENIED = "tool_permission_denied"
    INVALID_ARGUMENTS = "tool_invalid_arguments"
    TIMEOUT = "tool_timeout"
    CALL_LIMIT_EXCEEDED = "tool_call_limit_exceeded"
    EXECUTION_FAILED = "tool_execution_failed"
    CAPABILITY_DENIED = "tool_capability_denied"
    USER_SCOPE_DENIED = "tool_user_scope_denied"
    SECURITY_BLOCKED = "tool_security_blocked"
    FAILURE_BUDGET_EXHAUSTED = "tool_failure_budget_exhausted"


class SearchCatalogInput(PlatformModel):
    """Validated arguments for the catalog search tool."""

    query: str = Field(default="", max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    min_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    max_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    limit: int = Field(default=10, ge=1, le=50)
    in_stock_only: bool = Field(default=True)

    @field_validator("query", "category")
    @classmethod
    def validate_safe_query_text(cls, value: str | None) -> str | None:
        """Reject shell/path/markup payloads in catalog search text."""
        if value is not None:
            _validate_safe_text(value, "query/category")
        return value

    @model_validator(mode="after")
    def validate_price_range(self) -> SearchCatalogInput:
        """Reject inverted price bounds."""
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price must not be greater than max_price")
        return self


class SearchCatalogOutput(PlatformModel):
    """Structured catalog tool result."""

    products: list[Product] = Field(default_factory=list)
    matched_count: int = Field(ge=0)
    source: DataSource
    retrieval_source: str | None = Field(default=None, max_length=64)
    retrieval_scores: dict[str, float] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list, max_length=20)


class CheckInventoryInput(PlatformModel):
    """Validated arguments for one inventory lookup."""

    product_id: str = Field(min_length=1, max_length=64)

    @field_validator("product_id")
    @classmethod
    def validate_product_id(cls, value: str) -> str:
        """Require a safe catalog identifier, not a path or shell fragment."""
        _validate_safe_text(value, "product_id")
        if not _IDENTIFIER.fullmatch(value):
            raise ValueError("product_id has an invalid format")
        return value


class CheckInventoryOutput(PlatformModel):
    """Inventory result with an explicit missing-record state."""

    product_id: str = Field(min_length=1, max_length=64)
    found: bool
    stock: int | None = Field(default=None, ge=0)
    available: bool
    low_stock: bool
    low_stock_threshold: int = Field(ge=0, le=100)
    source: str = Field(min_length=1, max_length=64)
    warnings: list[str] = Field(default_factory=list, max_length=10)


class GetUserProfileInput(PlatformModel):
    """Validated arguments for the user profile tool."""

    user_id: str = Field(min_length=1, max_length=128)

    @field_validator("user_id")
    @classmethod
    def validate_user_id(cls, value: str) -> str:
        """Require a safe opaque user identifier."""
        _validate_safe_text(value, "user_id")
        if not _IDENTIFIER.fullmatch(value):
            raise ValueError("user_id has an invalid format")
        return value


class GetUserProfileOutput(PlatformModel):
    """Profile result with an explicit not-found state."""

    user_id: str = Field(min_length=1, max_length=128)
    found: bool
    profile: UserProfileOutput | None = None
    source: str | None = Field(default=None, max_length=64)
    warnings: list[str] = Field(default_factory=list, max_length=10)


class ToolExecutionResult(PlatformModel):
    """Uniform executor result returned to an Agent."""

    model_config = ConfigDict(extra="forbid", validate_assignment=True)

    tool_name: str = Field(min_length=1, max_length=100)
    success: bool
    output: dict[str, Any] | None = None
    error_code: str | None = Field(default=None, max_length=64)
    error_message: str | None = Field(default=None, max_length=1000)
    latency_ms: float = Field(default=0.0, ge=0.0)
    attempts: int = Field(default=1, ge=1, le=10)
    retry_count: int = Field(default=0, ge=0, le=9)
    warnings: list[str] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_failure(self) -> ToolExecutionResult:
        """Require a code and message for failures and no error on success."""
        if not self.success and not self.error_code:
            raise ValueError("failed tool result must include error_code")
        if self.success and self.error_code is not None:
            raise ValueError("successful tool result must not include error_code")
        return self


@dataclass(frozen=True)
class ToolDefinition:
    """Immutable tool metadata used by both the registry and LLM schema."""

    name: str
    description: str
    input_model: type[BaseModel]
    output_model: type[BaseModel]
    allowed_agents: frozenset[str]
    required_capabilities: frozenset[str] = frozenset()
    read_only: bool = True
    data_scope: Literal["public", "current_user", "admin"] = "public"
    max_calls: int = 2
    timeout_seconds: float = 5.0
    max_retries: int = 0

    def llm_schema(self) -> dict[str, Any]:
        """Return an OpenAI-compatible function schema."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.input_model.model_json_schema(),
            },
        }


@dataclass
class ToolCallBudget:
    """Per-agent-run tool invocation budget."""

    max_calls: int
    used: int = 0
    per_tool_used: dict[str, int] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.max_calls <= 0:
            raise ValueError("max_calls must be positive")

    @property
    def remaining(self) -> int:
        """Return remaining calls without consuming one."""
        return max(0, self.max_calls - self.used)

    def consume(
        self,
        tool_name: str | None = None,
        *,
        per_tool_max: int | None = None,
    ) -> bool:
        """Consume one call, optionally enforcing a per-tool cap."""
        if self.used >= self.max_calls:
            return False
        if tool_name is not None and per_tool_max is not None:
            used_for_tool = self.per_tool_used.get(tool_name, 0)
            if used_for_tool >= per_tool_max:
                return False
            self.per_tool_used[tool_name] = used_for_tool + 1
        self.used += 1
        return True


class BaseTool:
    """Base class for concrete adapters over existing repositories/services."""

    definition: ToolDefinition

    async def run(self, payload: BaseModel) -> BaseModel:
        """Execute the tool with an already schema-validated input model."""
        raise NotImplementedError
