"""Contracts for the in-process multi-turn conversation demo."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import Field, model_validator

from agentic_commerce_platform.domain.models import PlatformModel
from agentic_commerce_platform.orchestration.models import WorkflowRecommendationResponse

__all__ = [
    "ConversationCreateRequest",
    "ConversationCreateResponse",
    "ConversationMessage",
    "ConversationMessageRequest",
    "ConversationResponse",
    "ConversationTurnResponse",
]


class ConversationCreateRequest(PlatformModel):
    user_id: str = Field(min_length=1, max_length=128)
    query: str = Field(default="", max_length=200)
    category: str | None = Field(default=None, max_length=64)
    min_price: float | None = Field(default=None, ge=0, le=1_000_000)
    max_price: float | None = Field(default=None, ge=0, le=1_000_000)
    num_items: int = Field(default=3, ge=1, le=10)
    hitl_demo: bool = False

    @model_validator(mode="after")
    def validate_price_range(self) -> ConversationCreateRequest:
        if (
            self.min_price is not None
            and self.max_price is not None
            and self.min_price > self.max_price
        ):
            raise ValueError("min_price must not be greater than max_price")
        return self


class ConversationCreateResponse(PlatformModel):
    conversation_id: str
    user_id: str
    created_at: datetime


class ConversationMessageRequest(PlatformModel):
    message: str = Field(min_length=1, max_length=500)


class ConversationMessage(PlatformModel):
    role: Literal["user", "assistant"]
    content: str
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    workflow_id: str | None = None


class ConversationResponse(PlatformModel):
    conversation_id: str
    user_id: str
    created_at: datetime
    query: str
    category: str | None
    min_price: float | None
    max_price: float | None
    num_items: int
    hitl_demo: bool
    messages: list[ConversationMessage] = Field(default_factory=list)


class ConversationTurnResponse(PlatformModel):
    conversation_id: str
    turn_index: int
    assistant_message: str
    query: str
    context: dict[str, Any] = Field(default_factory=dict)
    workflow: WorkflowRecommendationResponse
