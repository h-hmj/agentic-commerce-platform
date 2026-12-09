"""Phase-seven lightweight local performance and concurrency checks.

Thresholds are deliberately loose. They are smoke checks on this process, not
production latency or throughput SLOs.
"""

from __future__ import annotations

import asyncio
import time
from concurrent.futures import ThreadPoolExecutor

from agentic_commerce_platform.api.composition import build_phase4_resources
from agentic_commerce_platform.benchmarks.run import run_benchmarks
from agentic_commerce_platform.domain.errors import ApprovalConflictError
from agentic_commerce_platform.domain.phase6_models import ApprovalStatus
from agentic_commerce_platform.domain.models import PlatformModel
from agentic_commerce_platform.infrastructure.approvals.in_memory import (
    InMemoryApprovalStore,
)
from agentic_commerce_platform.infrastructure.llm import MockLLMProvider
from agentic_commerce_platform.infrastructure.observability.trace_recorder import (
    TraceRecorder,
)
from agentic_commerce_platform.infrastructure.observability.trace_store import (
    InMemoryTraceStore,
)
from agentic_commerce_platform.mcp_server import build_mcp_server
from agentic_commerce_platform.tools import (
    BaseTool,
    ToolDefinition,
    ToolExecutor,
    ToolRegistry,
)


def test_health_and_one_offline_workflow_are_bounded(client) -> None:
    """A local health call and workflow finish without external services."""
    started = time.perf_counter()
    health = client.get("/health")
    health_seconds = time.perf_counter() - started
    assert health.status_code == 200
    assert health_seconds < 2.0

    started = time.perf_counter()
    workflow = client.post(
        "/api/v1/workflow/recommend",
        json={
            "user_id": "u-demo-001",
            "scene": "home",
            "num_items": 2,
            "context": {"keywords": ["python"]},
        },
    )
    workflow_seconds = time.perf_counter() - started
    assert workflow.status_code == 200
    assert workflow.json()["workflow_status"] in {"success", "partial_success"}
    assert workflow_seconds < 10.0


def test_multiple_concurrent_workflows_complete(client) -> None:
    """Concurrent in-process requests do not deadlock or fail."""

    def call(_: int) -> int:
        return client.post(
            "/api/v1/workflow/recommend",
            json={
                "user_id": "u-demo-001",
                "scene": "home",
                "num_items": 2,
                "context": {"keywords": ["python"]},
            },
        ).status_code

    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=4) as pool:
        statuses = list(pool.map(call, range(6)))
    elapsed = time.perf_counter() - started

    assert statuses == [200] * 6
    assert elapsed < 30.0


def test_mcp_concurrent_calls_are_safe_and_structured(test_settings) -> None:
    """MCP tool calls can run concurrently and preserve current_user denial."""
    settings = test_settings.model_copy(update={"mcp_enabled": True})
    resources = build_phase4_resources(settings, MockLLMProvider())
    server = build_mcp_server(settings, resources=resources)

    async def calls() -> list[tuple]:
        return await asyncio.gather(
            *(
                server.call_tool("search_catalog", {"query": "python", "limit": 2})
                for _ in range(5)
            )
        )

    results = asyncio.run(calls())
    assert all(result[1]["success"] for result in results)
    assert len({result[1]["request_id"] for result in results}) == 5

    cross = asyncio.run(
        server.call_tool("get_user_profile", {"user_id": "u-other"})
    )
    assert cross[1]["error_code"] == "tool_user_scope_denied"


def test_trace_store_concurrent_writes() -> None:
    """TraceStore retains all bounded writes under concurrency."""
    store = InMemoryTraceStore(max_entries=100)
    recorder = TraceRecorder(store)

    def write(index: int) -> None:
        trace = recorder.start_agent(
            agent_name="benchmark",
            request_id=f"trace-{index}",
            user_id="u-demo-001",
            input_summary={"index": index},
            used_mock_llm=True,
            used_real_llm=False,
        )
        recorder.finish_agent(
            trace,
            status="success",
            output_summary={"index": index},
            latency_ms=0,
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(write, range(40)))

    assert store.count() == 40


def test_approval_concurrent_transition_has_one_winner() -> None:
    """Two concurrent decisions produce one approval and one conflict."""
    store = InMemoryApprovalStore(ttl_seconds=1800, reviewer_ids={"demo-reviewer"})
    request = store.create(
        workflow_id="concurrent-approval",
        request_type="marketing_release",
        target_id="p-001",
        reason="concurrency",
        proposed_action="publish_marketing_copy",
    )

    def decide(_: int) -> str:
        try:
            store.decide(
                request.approval_id,
                status=ApprovalStatus.APPROVED,
                operator_id="demo-reviewer",
            )
            return "approved"
        except ApprovalConflictError:
            return "conflict"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(decide, range(2)))

    assert sorted(outcomes) == ["approved", "conflict"]


class _SlowInput(PlatformModel):
    value: str


class _SlowOutput(PlatformModel):
    value: str


class _SlowTool(BaseTool):
    definition = ToolDefinition(
        name="slow_tool",
        description="Deliberately slow tool for timeout testing.",
        input_model=_SlowInput,
        output_model=_SlowOutput,
        allowed_agents=frozenset({"test_agent"}),
        read_only=True,
        timeout_seconds=0.01,
    )

    async def run(self, payload: _SlowInput) -> _SlowOutput:
        await asyncio.sleep(0.2)
        return _SlowOutput(value=payload.value)


def test_tool_timeout_does_not_block_forever() -> None:
    """A slow tool returns a structured timeout rather than hanging."""
    registry = ToolRegistry()
    registry.register(_SlowTool())
    executor = ToolExecutor(registry, timeout_seconds=0.01, max_retries=0)

    result = asyncio.run(
        executor.execute(
            "slow_tool",
            {"value": "x"},
            agent_name="test_agent",
            user_id="u-demo-001",
        )
    )

    assert result.success is False
    assert result.error_code == "tool_timeout"


def test_benchmark_entry_point_returns_local_report() -> None:
    """The benchmark command returns counts, latency, and no external claim."""
    report = run_benchmarks(iterations=2, concurrency=2)
    assert report["provider"] == "mock"
    assert report["external_services"] is False
    assert "not a production SLA" in report["note"]
    assert report["checks"]
    assert all("p95_ms" in check for check in report["checks"])
