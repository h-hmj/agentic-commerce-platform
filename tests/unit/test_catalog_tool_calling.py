"""CatalogAgent tool-calling success, failures, limits, and fallback tests."""

from __future__ import annotations

from typing import Any

from agentic_commerce_platform.agents.catalog_agent import CatalogAgent
from agentic_commerce_platform.domain.agent_models import CatalogInput, CatalogOutput
from agentic_commerce_platform.infrastructure.data import (
    InMemoryCatalogRepository,
    InMemoryInventoryRepository,
    InMemoryUserBehaviorRepository,
    InMemoryUserProfileRepository,
    InMemoryUserRepository,
)
from agentic_commerce_platform.infrastructure.llm import LLMCompletion, LLMToolCall, MockLLMProvider
from agentic_commerce_platform.infrastructure.observability.trace_recorder import TraceRecorder
from agentic_commerce_platform.infrastructure.observability.trace_store import InMemoryTraceStore
from agentic_commerce_platform.infrastructure.vector_store import (
    DeterministicEmbeddingProvider,
    InMemoryVectorStore,
)
from agentic_commerce_platform.services.embedding_service import EmbeddingService
from agentic_commerce_platform.services.profile_service import ProfileService
from agentic_commerce_platform.services.retrieval_service import RetrievalService
from agentic_commerce_platform.tools import (
    ToolExecutor,
    build_default_tool_registry,
)


def _env():
    catalog = InMemoryCatalogRepository()
    inventory = InMemoryInventoryRepository()
    provider = DeterministicEmbeddingProvider(dimensions=32)
    vector = InMemoryVectorStore()
    EmbeddingService(provider, vector).index_products(catalog.search())
    retrieval = RetrievalService(
        embedding_provider=provider,
        vector_store=vector,
        catalog_repository=catalog,
        inventory_repository=inventory,
        top_k=5,
        score_threshold=0.0,
    )
    profile_service = ProfileService(
        InMemoryUserBehaviorRepository(),
        MockLLMProvider(),
        profile_repository=InMemoryUserProfileRepository(),
    )
    registry = build_default_tool_registry(
        catalog_repository=catalog,
        inventory_repository=inventory,
        profile_service=profile_service,
        retrieval_service=retrieval,
        user_repository=InMemoryUserRepository({"u-demo-001"}),
    )
    trace_store = InMemoryTraceStore()
    trace_recorder = TraceRecorder(trace_store)
    executor = ToolExecutor(registry, trace_recorder=trace_recorder)
    return catalog, registry, executor, trace_store, trace_recorder


def _completion(*calls: LLMToolCall) -> LLMCompletion:
    return LLMCompletion(
        tool_calls=list(calls),
        finish_reason="tool_calls",
        provider="mock",
    )


def _call(name: str = "search_catalog", **arguments: Any) -> LLMToolCall:
    return LLMToolCall(call_id=f"call-{name}-{len(arguments)}", name=name, arguments=arguments)


async def test_catalog_agent_executes_real_tool_and_records_trace() -> None:
    """The LLM selects the tool; products and trace come from real adapters."""
    catalog, registry, executor, store, recorder = _env()
    provider = MockLLMProvider(
        tool_responses=[
            _completion(
                _call(
                    query="python",
                    category="books",
                    limit=3,
                )
            )
        ]
    )
    agent = CatalogAgent(
        catalog,
        provider,
        tool_registry=registry,
        tool_executor=executor,
        trace_recorder=recorder,
    )

    result = await agent.run(
        request=CatalogInput(query="python", category="books", limit=3),
        _workflow_id="wf-1",
        _user_id="u-demo-001",
    )
    output = CatalogOutput.model_validate(result.data)

    assert result.success is True
    assert result.trace_id is not None
    assert output.products
    assert output.retrieval_source == "vector"
    stored = store.get(result.trace_id)
    assert stored is not None
    assert stored.agent_name == "catalog_agent"
    assert stored.tool_calls
    assert stored.tool_calls[0].tool_name == "search_catalog"
    assert stored.tool_calls[0].status == "success"


async def test_invalid_tool_arguments_fall_back_to_direct_search() -> None:
    """Schema errors are reported but do not suppress safe catalog results."""
    catalog, registry, executor, _store, recorder = _env()
    provider = MockLLMProvider(
        tool_responses=[
            _completion(_call(query="python", limit="not-an-int"))
        ]
    )
    agent = CatalogAgent(
        catalog,
        provider,
        tool_registry=registry,
        tool_executor=executor,
        trace_recorder=recorder,
    )
    result = await agent.run(request=CatalogInput(query="python", limit=3))
    output = CatalogOutput.model_validate(result.data)

    assert result.success is True
    assert output.products
    assert any("tool_invalid_arguments" in item for item in output.warnings)


async def test_unknown_and_unauthorized_tools_fall_back() -> None:
    """Unknown names and catalog-agent permission violations are safe fallbacks."""
    catalog, registry, executor, _store, recorder = _env()
    for call in (
        _call("missing_tool", product_id="p-001"),
        _call("check_inventory", product_id="p-001"),
    ):
        provider = MockLLMProvider(tool_responses=[_completion(call)])
        agent = CatalogAgent(
            catalog,
            provider,
            tool_registry=registry,
            tool_executor=executor,
            trace_recorder=recorder,
        )
        result = await agent.run(request=CatalogInput(query="python", limit=3))
        output = CatalogOutput.model_validate(result.data)
        assert result.success is True
        assert output.products
        assert any(
            warning in {"tool_not_found", "tool_permission_denied"}
            for warning in output.warnings
        )


async def test_llm_unavailable_and_no_tool_call_fall_back() -> None:
    """Provider outages and text-only completions keep deterministic search."""
    catalog, registry, executor, _store, recorder = _env()

    unavailable = CatalogAgent(
        catalog,
        MockLLMProvider(fail=True),
        tool_registry=registry,
        tool_executor=executor,
        trace_recorder=recorder,
    )
    unavailable_result = await unavailable.run(request=CatalogInput(query="python"))
    unavailable_output = CatalogOutput.model_validate(unavailable_result.data)
    assert unavailable_result.success is True
    assert unavailable_output.products
    assert unavailable_output.degraded is True
    assert unavailable_output.source.value == "in_memory_demo"
    assert "tool_llm_failed" in unavailable_output.warnings

    text_only = CatalogAgent(
        catalog,
        MockLLMProvider(tool_responses=[LLMCompletion(content="I cannot use tools.")]),
        tool_registry=registry,
        tool_executor=executor,
        trace_recorder=recorder,
    )
    text_result = await text_only.run(request=CatalogInput(query="python"))
    text_output = CatalogOutput.model_validate(text_result.data)
    assert text_result.success is True
    assert text_output.products
    assert "tool_llm_no_call" in text_output.warnings


async def test_tool_call_budget_is_enforced() -> None:
    """Only the configured number of tool calls are executed."""
    catalog, registry, executor, store, recorder = _env()
    provider = MockLLMProvider(
        tool_responses=[
            _completion(
                _call(query="python", limit=3),
                _call(query="python", limit=3),
                _call(query="python", limit=3),
            )
        ]
    )
    agent = CatalogAgent(
        catalog,
        provider,
        tool_registry=registry,
        tool_executor=executor,
        max_tool_calls=1,
        trace_recorder=recorder,
    )
    result = await agent.run(request=CatalogInput(query="python", limit=3))
    output = CatalogOutput.model_validate(result.data)

    assert result.success is True
    assert output.products
    assert "tool_call_limit_exceeded" in output.warnings
    stored = store.get(result.trace_id)
    assert stored is not None
    assert len(stored.tool_calls) == 3
    assert [call.status for call in stored.tool_calls] == [
        "success",
        "failed",
        "failed",
    ]


def test_no_tool_runtime_preserves_phase_four_catalog_behavior() -> None:
    """Existing direct constructor remains compatible without tool dependencies."""
    catalog = InMemoryCatalogRepository()
    agent = CatalogAgent(catalog, MockLLMProvider())
    assert agent._tool_executor is None
    assert agent._tool_registry is None
