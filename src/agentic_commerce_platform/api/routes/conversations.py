"""In-process multi-turn conversation endpoints layered over the workflow."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException

from agentic_commerce_platform.api.dependencies import get_conversation_service
from agentic_commerce_platform.domain.conversation_models import (
    ConversationCreateRequest,
    ConversationCreateResponse,
    ConversationMessageRequest,
    ConversationResponse,
    ConversationTurnResponse,
)
from agentic_commerce_platform.domain.models import ErrorResponse
from agentic_commerce_platform.services.conversation_service import ConversationService

__all__ = ["router"]

router = APIRouter(tags=["conversations"])


@router.post(
    "/conversations",
    response_model=ConversationCreateResponse,
    summary="Create an in-memory conversation for the demo",
    status_code=201,
)
async def create_conversation(
    payload: ConversationCreateRequest,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> ConversationCreateResponse:
    """Create a session; business facts still come from the workflow."""
    return await service.create(payload)


@router.get(
    "/conversations/{conversation_id}",
    response_model=ConversationResponse,
    responses={404: {"model": ErrorResponse, "description": "Conversation not found."}},
)
async def get_conversation(
    conversation_id: str,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> ConversationResponse:
    response = service.get(conversation_id)
    if response is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return response


@router.post(
    "/conversations/{conversation_id}/messages",
    response_model=ConversationTurnResponse,
    responses={
        404: {"model": ErrorResponse, "description": "Conversation not found."},
        422: {"model": ErrorResponse, "description": "Request validation failed."},
    },
    summary="Send a follow-up message and run the workflow with session context",
)
async def send_conversation_message(
    conversation_id: str,
    payload: ConversationMessageRequest,
    service: Annotated[ConversationService, Depends(get_conversation_service)],
) -> ConversationTurnResponse:
    try:
        return await service.send_message(conversation_id, payload.message)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Conversation not found.") from exc
