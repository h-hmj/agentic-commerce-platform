"""Service for invoking the catalog/RAG/tool-calling agent independently."""

from __future__ import annotations

from agentic_commerce_platform.agents.catalog_agent import CatalogAgent
from agentic_commerce_platform.domain.agent_models import CatalogInput, CatalogOutput
from agentic_commerce_platform.domain.ports import CatalogRepository, RetrievalPort
from agentic_commerce_platform.infrastructure.llm.base import LLMProvider
from agentic_commerce_platform.infrastructure.observability.trace_recorder import (
    TraceRecorder,
)
from agentic_commerce_platform.infrastructure.security.checker import (
    InputSafetyChecker,
)
from agentic_commerce_platform.services.agent_runner import run_agent_for_output
from agentic_commerce_platform.tools.executor import ToolExecutor
from agentic_commerce_platform.tools.registry import ToolRegistry

__all__ = ["CatalogService"]


class CatalogService:
    """Call the catalog agent with optional RAG and Tool Calling dependencies."""

    def __init__(
        self,
        catalog_repository: CatalogRepository,
        llm_provider: LLMProvider,
        *,
        retrieval_service: RetrievalPort | None = None,
        tool_registry: ToolRegistry | None = None,
        tool_executor: ToolExecutor | None = None,
        max_tool_calls: int = 2,
        trace_recorder: TraceRecorder | None = None,
        security_checker: InputSafetyChecker | None = None,
        agent_timeout_seconds: float = 8.0,
    ) -> None:
        """Create the service and inject its agent dependencies."""
        self._agent = CatalogAgent(
            catalog_repository,
            llm_provider,
            retrieval_service=retrieval_service,
            tool_registry=tool_registry,
            tool_executor=tool_executor,
            max_tool_calls=max_tool_calls,
            trace_recorder=trace_recorder,
            security_checker=security_checker,
            timeout_seconds=agent_timeout_seconds,
        )

    @property
    def agent(self) -> CatalogAgent:
        """Return the service-owned agent for introspection in tests."""
        return self._agent

    async def search_products(self, request: CatalogInput) -> CatalogOutput:
        """Search products for one validated filter request."""
        return await run_agent_for_output(self._agent, request, CatalogOutput)
