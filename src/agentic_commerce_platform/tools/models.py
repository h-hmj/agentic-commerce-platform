"""Structured tool contracts, results, and error codes."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from agentic_commerce_platform.domain.agent_models import UserProfileOutput
from agentic_commerce_platform.domain.enums import DataSource
from agentic_commerce_platform.domain.models import PlatformModel, Product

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


class SearchCatalogInput(PlatformModel):
    """Validated arguments for the catalog search tool."""

    query: str = Field(default="", max_length=200)
    category: str | None = Field(default=None, min_length=1, max_length=100)
    min_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    max_price: Decimal | None = Field(default=None, ge=Decimal("0"))
    limit: int = Field(default=10, ge=1, le=50)
    in_stock_only: bool = Field(default=True)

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
    timeout_seconds: float = 5.0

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

    def __post_init__(self) -> None:
        if self.max_calls <= 0:
            raise ValueError("max_calls must be positive")

    @property
    def remaining(self) -> int:
        """Return remaining calls without consuming one."""
        return max(0, self.max_calls - self.used)

    def consume(self) -> bool:
        """Consume one call; return false when the budget is exhausted."""
        if self.used >= self.max_calls:
            return False
        self.used += 1
        return True


class BaseTool:
    """Base class for concrete adapters over existing repositories/services."""

    definition: ToolDefinition

    async def run(self, payload: BaseModel) -> BaseModel:
        """Execute the tool with an already schema-validated input model."""
        raise NotImplementedError
