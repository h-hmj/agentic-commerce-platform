"""Read-only access to bounded in-memory execution traces."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Path

from agentic_commerce_platform.api.dependencies import get_trace_store
from agentic_commerce_platform.domain.models import ErrorResponse
from agentic_commerce_platform.domain.trace_models import AgentExecutionTrace
from agentic_commerce_platform.infrastructure.observability.trace_store import (
    InMemoryTraceStore,
)

__all__ = ["router"]

router = APIRouter(tags=["traces"])


@router.get(
    "/traces/{trace_id}",
    response_model=AgentExecutionTrace,
    summary="Read one in-memory agent execution trace",
    responses={
        404: {"model": ErrorResponse, "description": "Trace not found."},
    },
)
async def get_trace(
    trace_id: Annotated[str, Path(min_length=1, max_length=64)],
    store: Annotated[InMemoryTraceStore, Depends(get_trace_store)],
) -> AgentExecutionTrace:
    """Return a safe trace or an explicit 404; traces are not persisted."""
    trace = store.get(trace_id)
    if trace is None:
        raise HTTPException(status_code=404, detail="Execution trace not found.")
    return trace
