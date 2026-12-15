"""Tool registry, executor, schemas, permissions, timeout, and budget tests."""

from __future__ import annotations

import asyncio

import pytest
from pydantic import Field

from agentic_commerce_platform.domain.enums import DataSource
from agentic_commerce_platform.domain.models import PlatformModel
from agentic_commerce_platform.infrastructure.data import (
    InMemoryCatalogRepository,
    InMemoryInventoryRepository,
    InMemoryUserBehaviorRepository,
    InMemoryUserProfileRepository,
    InMemoryUserRepository,
)
from agentic_commerce_platform.infrastructure.llm import MockLLMProvider
from agentic_commerce_platform.infrastructure.observability.trace_recorder import (
    TraceRecorder,
)
from agentic_commerce_platform.infrastructure.observability.trace_store import (
    InMemoryTraceStore,
)
from agentic_commerce_platform.infrastructure.vector_store import (
    DeterministicEmbeddingProvider,
    InMemoryVectorStore,
)
from agentic_commerce_platform.services.embedding_service import EmbeddingService
from agentic_commerce_platform.services.profile_service import ProfileService
from agentic_commerce_platform.services.retrieval_service import RetrievalService
from agentic_commerce_platform.tools import (
    BaseTool,
    CatalogSearchTool,
    CheckInventoryInput,
    GetUserProfileInput,
    InventoryQueryTool,
    SearchCatalogInput,
    ToolCallBudget,
    ToolDefinition,
    ToolErrorCode,
    ToolExecutor,
    ToolNotFoundError,
    ToolPermissionError,
    ToolRegistry,
    UserProfileQueryTool,
    build_default_tool_registry,
)


class EchoInput(PlatformModel):
    value: int = Field(ge=0)


class EchoOutput(PlatformModel):
    value: int


class EchoTool(BaseTool):
    definition = ToolDefinition(
        name="echo_tool",
        description="Echo one value.",
        input_model=EchoInput,
        output_model=EchoOutput,
        allowed_agents=frozenset({"agent-a"}),
        timeout_seconds=1.0,
    )

    async def run(self, payload: EchoInput) -> EchoOutput:
        return EchoOutput(value=payload.value)


class SlowTool(EchoTool):
    definition = ToolDefinition(
        name="slow_tool",
        description="Sleep longer than its timeout.",
        input_model=EchoInput,
        output_model=EchoOutput,
        allowed_agents=frozenset({"agent-a"}),
        timeout_seconds=0.001,
    )

    async def run(self, payload: EchoInput) -> EchoOutput:
        await asyncio.sleep(0.05)
        return EchoOutput(value=payload.value)


class FailTool(EchoTool):
    definition = ToolDefinition(
        name="fail_tool",
        description="Raise a repository-like error.",
        input_model=EchoInput,
        output_model=EchoOutput,
        allowed_agents=frozenset({"agent-a"}),
        timeout_seconds=1.0,
    )

    async def run(self, payload: EchoInput) -> EchoOutput:
        raise RuntimeError("repository unavailable")


def _trace():
    store = InMemoryTraceStore()
    recorder = TraceRecorder(store)
    trace = recorder.start_agent(
        agent_name="agent-a",
        request_id="request-1",
        user_id="u-1",
        input_summary={"request": "test"},
        used_mock_llm=True,
        used_real_llm=False,
    )
    assert trace is not None
    return store, recorder, trace


def test_registry_register_lookup_schema_and_permission() -> None:
    """Registry validates names, duplicates, lookup, and allowlists."""
    registry = ToolRegistry()
    registry.register(EchoTool())
    assert registry.get("echo_tool").definition.name == "echo_tool"
    assert registry.names() == ("echo_tool",)
    assert registry.schemas_for_agent("agent-a")[0]["function"]["name"] == "echo_tool"
    assert registry.schemas_for_agent("agent-b") == []

    with pytest.raises(ValueError):
        registry.register(EchoTool())
    with pytest.raises(ToolNotFoundError):
        registry.get("missing_tool")
    with pytest.raises(ToolPermissionError):
        registry.ensure_allowed(registry.get("echo_tool"), "agent-b")


async def test_executor_success_and_trace() -> None:
    """Executor validates input/output and records a successful tool trace."""
    store, recorder, trace = _trace()
    executor = ToolExecutor(ToolRegistry(), trace_recorder=recorder)
    executor._registry.register(EchoTool())  # type: ignore[attr-defined]

    result = await executor.execute(
        "echo_tool",
        {"value": 7},
        agent_name="agent-a",
        trace=trace,
        budget=ToolCallBudget(max_calls=1),
    )
    assert result.success is True
    assert result.output == {"value": 7}
    recorder.finish_agent(
        trace,
        status="success",
        output_summary=result.output,
        latency_ms=1,
    )
    stored = store.get(trace.trace_id)
    assert stored is not None
    assert stored.tool_calls[0].tool_name == "echo_tool"
    assert stored.tool_calls[0].status == "success"


async def test_executor_invalid_arguments_not_found_and_permission() -> None:
    """Schema, lookup, and permission failures are distinct and safe."""
    executor = ToolExecutor(ToolRegistry())
    executor._registry.register(EchoTool())  # type: ignore[attr-defined]

    invalid = await executor.execute(
        "echo_tool", {"value": -1}, agent_name="agent-a"
    )
    assert invalid.error_code == ToolErrorCode.INVALID_ARGUMENTS.value

    missing = await executor.execute(
        "missing_tool", {}, agent_name="agent-a"
    )
    assert missing.error_code == ToolErrorCode.NOT_FOUND.value

    denied = await executor.execute("echo_tool", {"value": 1}, agent_name="agent-b")
    assert denied.error_code == ToolErrorCode.PERMISSION_DENIED.value


async def test_executor_timeout_budget_and_tool_exception() -> None:
    """Timeout, call limit, and repository exceptions become explicit failures."""
    registry = ToolRegistry()
    registry.register(SlowTool())
    registry.register(FailTool())
    registry.register(EchoTool())
    executor = ToolExecutor(registry)

    timed_out = await executor.execute(
        "slow_tool", {"value": 1}, agent_name="agent-a"
    )
    assert timed_out.error_code == ToolErrorCode.TIMEOUT.value

    failed = await executor.execute(
        "fail_tool", {"value": 1}, agent_name="agent-a"
    )
    assert failed.error_code == ToolErrorCode.EXECUTION_FAILED.value

    budget = ToolCallBudget(max_calls=1)
    first = await executor.execute(
        "echo_tool", {"value": 1}, agent_name="agent-a", budget=budget
    )
    assert first.success is True
    assert (await executor.execute(
        "fail_tool", {"value": 1}, agent_name="agent-a", budget=budget
    )).error_code == ToolErrorCode.CALL_LIMIT_EXCEEDED.value


def _catalog_service() -> tuple[CatalogSearchTool, InventoryQueryTool]:
    catalog = InMemoryCatalogRepository()
    inventory = InMemoryInventoryRepository()
    provider = DeterministicEmbeddingProvider(dimensions=32)
    store = InMemoryVectorStore()
    EmbeddingService(provider, store).index_products(catalog.search())
    retrieval = RetrievalService(
        embedding_provider=provider,
        vector_store=store,
        catalog_repository=catalog,
        inventory_repository=inventory,
        top_k=5,
        score_threshold=0.0,
    )
    return (
        CatalogSearchTool(
            catalog,
            retrieval_service=retrieval,
            inventory_repository=inventory,
        ),
        InventoryQueryTool(inventory),
    )


async def test_catalog_and_inventory_tools_use_real_repositories() -> None:
    """Concrete tools return repository products and explicit missing inventory."""
    catalog_tool, inventory_tool = _catalog_service()
    catalog = await catalog_tool.run(SearchCatalogInput(query="python", limit=3))
    assert catalog.products
    assert catalog.source is DataSource.IN_MEMORY_DEMO
    assert "p-001" in {product.product_id for product in catalog.products}

    stock = await inventory_tool.run(CheckInventoryInput(product_id="p-001"))
    assert stock.found is True
    assert stock.stock == 12
    assert stock.available is True

    missing = await inventory_tool.run(CheckInventoryInput(product_id="missing"))
    assert missing.found is False
    assert missing.stock is None
    assert missing.available is False
    assert "inventory_record_missing" in missing.warnings


async def test_profile_tool_known_and_unknown_user() -> None:
    """Profile tool reuses ProfileService and never fabricates unknown users."""
    profile_service = ProfileService(
        InMemoryUserBehaviorRepository(),
        MockLLMProvider(),
        profile_repository=InMemoryUserProfileRepository(),
    )
    user_repository = InMemoryUserRepository({"u-demo-001"})
    tool = UserProfileQueryTool(profile_service, user_repository=user_repository)

    known = await tool.run(GetUserProfileInput(user_id="u-demo-001"))
    assert known.found is True
    assert known.profile is not None
    assert known.profile.user_id == "u-demo-001"

    unknown = await tool.run(GetUserProfileInput(user_id="unknown-user"))
    assert unknown.found is False
    assert unknown.profile is None


def test_default_registry_contains_three_tools_with_agent_allowlists() -> None:
    """The factory wires the documented default tool set without globals."""
    catalog_tool, inventory_tool = _catalog_service()
    profile_service = ProfileService(
        InMemoryUserBehaviorRepository(),
        MockLLMProvider(),
        profile_repository=InMemoryUserProfileRepository(),
    )
    registry = build_default_tool_registry(
        catalog_repository=catalog_tool._catalog_repository,  # type: ignore[attr-defined]
        inventory_repository=inventory_tool._inventory_repository,  # type: ignore[attr-defined]
        profile_service=profile_service,
        retrieval_service=None,
        user_repository=InMemoryUserRepository({"u-demo-001"}),
    )
    assert set(registry.names()) == {"check_inventory", "get_user_profile", "search_catalog"}
    catalog_names = {
        item["function"]["name"] for item in registry.schemas_for_agent("catalog_agent")
    }
    assert catalog_names == {"search_catalog"}
    assert "check_inventory" in {
        item["function"]["name"] for item in registry.schemas_for_agent("inventory_agent")
    }
