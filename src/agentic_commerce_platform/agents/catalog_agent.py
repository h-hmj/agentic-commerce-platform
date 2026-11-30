"""Catalog search agent with optional LLM tool calling and safe fallback."""

from __future__ import annotations

import json
import logging
from typing import Any

from agentic_commerce_platform.agents.base import BaseAgent
from agentic_commerce_platform.domain.agent_models import (
    CatalogFilters,
    CatalogInput,
    CatalogOutput,
)
from agentic_commerce_platform.domain.models import AgentResult
from agentic_commerce_platform.domain.ports import CatalogRepository, RetrievalPort
from agentic_commerce_platform.domain.trace_models import AgentExecutionTrace
from agentic_commerce_platform.infrastructure.llm.base import (
    LLMProvider,
    ToolCallingProvider,
)
from agentic_commerce_platform.infrastructure.llm.models import LLMMessage
from agentic_commerce_platform.infrastructure.observability.trace_recorder import (
    TraceRecorder,
)
from agentic_commerce_platform.tools.executor import ToolExecutor
from agentic_commerce_platform.tools.models import (
    SearchCatalogOutput,
    ToolCallBudget,
    ToolErrorCode,
)
from agentic_commerce_platform.tools.registry import ToolRegistry

__all__ = ["CatalogAgent"]

logger = logging.getLogger(__name__)


class CatalogAgent(BaseAgent):
    """Search via an LLM-selected tool when configured, with deterministic fallback.

    Tool calling is optional and additive. Without a registry/executor the agent
    keeps its phase-four behavior. With both, the LLM may choose the registered
    ``search_catalog`` tool, but the actual products still come from the catalog
    repository/RAG service. A failed or malformed tool call falls back to direct
    retrieval rather than inventing data.
    """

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
        name: str = "catalog_agent",
        timeout_seconds: float = 8.0,
    ) -> None:
        """Initialize with repository, LLM, retrieval, and optional tool runtime."""
        if max_tool_calls <= 0:
            raise ValueError("max_tool_calls must be positive")
        self._catalog_repository = catalog_repository
        self._llm_provider = llm_provider
        self._retrieval_service = retrieval_service
        self._tool_registry = tool_registry
        self._tool_executor = tool_executor
        self._max_tool_calls = max_tool_calls
        super().__init__(
            name=name,
            timeout_seconds=timeout_seconds,
            trace_recorder=trace_recorder,
        )

    async def execute(self, **kwargs: Any) -> AgentResult:
        """Try the structured tool path, then fall back to direct retrieval."""
        request = kwargs.get("request")
        if not isinstance(request, CatalogInput):
            raise ValueError("CatalogAgent requires a CatalogInput via 'request'")

        trace = kwargs.get("_trace")
        if not isinstance(trace, AgentExecutionTrace):
            trace = None

        warnings: list[str] = []
        tool_output, tool_warnings = await self._try_tool_call(request, trace)
        warnings.extend(tool_warnings)
        if tool_output is not None:
            if tool_warnings:
                tool_output = tool_output.model_copy(
                    update={
                        "warnings": list(
                            dict.fromkeys([*tool_output.warnings, *tool_warnings])
                        )
                    }
                )
            return AgentResult(
                agent_name=self.name,
                success=True,
                data=tool_output.model_dump(mode="json"),
            )

        products, retrieval_source, retrieval_scores, retrieval_metadata, direct_warnings = (
            self._direct_search(request)
        )
        warnings.extend(direct_warnings)
        output = CatalogOutput(
            products=products[: request.limit],
            matched_count=len(products),
            query=request.query.strip(),
            filters=CatalogFilters(
                query=request.query.strip(),
                category=request.category.strip() if request.category else None,
                min_price=request.min_price,
                max_price=request.max_price,
            ),
            source=self._catalog_repository.source,
            retrieval_source=retrieval_source,
            retrieval_scores=retrieval_scores,
            retrieval_metadata=retrieval_metadata,
            warnings=warnings,
        )
        return AgentResult(
            agent_name=self.name,
            success=True,
            data=output.model_dump(mode="json"),
        )

    async def _try_tool_call(
        self,
        request: CatalogInput,
        trace: AgentExecutionTrace | None,
    ) -> tuple[CatalogOutput | None, list[str]]:
        """Run one LLM tool-calling cycle; return no output to trigger fallback."""
        if (
            not request.query.strip()
            or self._tool_registry is None
            or self._tool_executor is None
            or not isinstance(self._llm_provider, ToolCallingProvider)
        ):
            return None, []

        tools = self._tool_registry.schemas_for_agent(self.name)
        if not tools:
            return None, ["tool_registry_empty"]
        messages = [
            LLMMessage(
                role="system",
                content=(
                    "You are the catalog agent. Use the search_catalog tool for "
                    "product facts. Never invent products or inventory. Final "
                    "recommendation ranking is performed by business rules."
                ),
            ),
            LLMMessage(
                role="user",
                content=json.dumps(
                    {
                        "query": request.query.strip(),
                        "category": request.category,
                        "min_price": (
                            str(request.min_price)
                            if request.min_price is not None
                            else None
                        ),
                        "max_price": (
                            str(request.max_price)
                            if request.max_price is not None
                            else None
                        ),
                        "limit": request.limit,
                        "in_stock_only": True,
                    },
                    ensure_ascii=False,
                ),
            ),
        ]
        try:
            completion = await self._llm_provider.complete_with_tools(
                messages,
                tools,
                metadata={"agent": self.name, "request_id": id(request)},
            )
        except Exception:
            logger.warning("catalog_tool_llm_failed", exc_info=True)
            return None, ["tool_llm_failed"]
        if not completion.tool_calls:
            logger.info("catalog_tool_llm_returned_no_tool_call")
            return None, ["tool_llm_no_call"]

        budget = ToolCallBudget(max_calls=self._max_tool_calls)
        warnings: list[str] = []
        successful_outputs: list[SearchCatalogOutput] = []
        for call in completion.tool_calls:
            try:
                result = await self._tool_executor.execute(
                    call.name,
                    call.arguments,
                    agent_name=self.name,
                    trace=trace,
                    budget=budget,
                )
            except Exception:
                logger.warning("catalog_tool_executor_failed", exc_info=True)
                warnings.append("tool_execution_failed")
                continue
            if result.success and result.output is not None:
                try:
                    successful_outputs.append(
                        SearchCatalogOutput.model_validate(result.output)
                    )
                except Exception:
                    warnings.append("tool_output_invalid")
            else:
                warnings.append(
                    result.error_code or ToolErrorCode.EXECUTION_FAILED.value
                )

        if not successful_outputs:
            return None, warnings
        tool_output = successful_outputs[0]
        output = CatalogOutput(
            products=tool_output.products,
            matched_count=tool_output.matched_count,
            query=request.query.strip(),
            filters=CatalogFilters(
                query=request.query.strip(),
                category=request.category,
                min_price=request.min_price,
                max_price=request.max_price,
            ),
            source=tool_output.source,
            retrieval_source=tool_output.retrieval_source,
            retrieval_scores=tool_output.retrieval_scores,
            retrieval_metadata={"tool": "search_catalog"},
            warnings=list(dict.fromkeys([*tool_output.warnings, *warnings])),
        )
        return output, warnings

    def _direct_search(

        self,
        request: CatalogInput,
    ) -> tuple[list[Any], str | None, dict[str, float], dict[str, Any], list[str]]:
        """Preserve the phase-four direct RAG/repository fallback path."""
        category = request.category.strip() if request.category else None
        warnings: list[str] = []
        retrieval_source: str | None = None
        retrieval_scores: dict[str, float] = {}
        retrieval_metadata: dict[str, Any] = {}

        if request.query.strip() and self._retrieval_service is not None:
            try:
                retrieval = self._retrieval_service.search(
                    request.query,
                    category=category,
                    min_price=request.min_price,
                    max_price=request.max_price,
                    top_k=request.limit,
                )
                products = [candidate.product for candidate in retrieval.candidates]
                warnings.extend(retrieval.warnings)
                retrieval_source = retrieval.retrieval_source
                retrieval_scores = {
                    candidate.product.product_id: candidate.score
                    for candidate in retrieval.candidates
                }
                retrieval_metadata = {
                    "embedding_model": retrieval.embedding_model,
                    "top_k": request.limit,
                }
                return (
                    products,
                    retrieval_source,
                    retrieval_scores,
                    retrieval_metadata,
                    warnings,
                )
            except Exception:
                logger.exception("catalog_retrieval_fallback")
                warnings.append("retrieval_failed")
                retrieval_source = "fallback"
                retrieval_metadata = {"fallback": "repository_keyword"}

        products = self._catalog_repository.search(
            query=request.query,
            category=category,
            min_price=request.min_price,
            max_price=request.max_price,
            active_only=True,
        )
        if retrieval_source is None:
            retrieval_source = self._catalog_repository.source.value
        return (
            products,
            retrieval_source,
            retrieval_scores,
            retrieval_metadata,
            warnings,
        )
