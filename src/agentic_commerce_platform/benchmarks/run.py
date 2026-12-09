"""Tiny offline benchmark entry point for local engineering checks.

These numbers describe this machine and this test process only. They are not
production latency, throughput, or SLA measurements.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from typing import Any

from fastapi.testclient import TestClient

from agentic_commerce_platform.api.app import create_app
from agentic_commerce_platform.api.composition import build_phase4_resources
from agentic_commerce_platform.domain.errors import ApprovalConflictError
from agentic_commerce_platform.domain.phase6_models import ApprovalStatus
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
from agentic_commerce_platform.settings import Settings

__all__ = ["main", "run_benchmarks"]


def _percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(len(ordered) * p) - 1))
    return ordered[index]


def _summary(
    *,
    label: str,
    durations: list[float],
    successes: int,
    failures: int,
    errors: list[str],
) -> dict[str, Any]:
    return {
        "name": label,
        "requests": len(durations),
        "successes": successes,
        "failures": failures,
        "average_ms": round(sum(durations) / len(durations), 2) if durations else 0.0,
        "p95_ms": round(_percentile(durations, 0.95), 2),
        "max_ms": round(max(durations), 2) if durations else 0.0,
        "errors": errors[:10],
    }


def _settings(iterations: int) -> Settings:
    return Settings(
        _env_file=None,
        app_env="test",
        log_level="ERROR",
        llm_provider="mock",
        use_real_adapters=False,
        redis_enabled=False,
        hitl_enabled=False,
        mcp_enabled=True,
    )


def _workflow_benchmark(
    iterations: int,
    concurrency: int,
    settings: Settings,
) -> tuple[dict[str, Any], dict[str, Any]]:
    app = create_app(settings)
    sequential_durations: list[float] = []
    sequential_errors: list[str] = []
    sequential_success = 0
    with TestClient(app) as client:
        for _ in range(iterations):
            started = time.perf_counter()
            response = client.post(
                "/api/v1/workflow/recommend",
                json={
                    "user_id": "u-demo-001",
                    "scene": "home",
                    "num_items": 2,
                    "context": {"keywords": ["python"]},
                },
            )
            sequential_durations.append((time.perf_counter() - started) * 1000)
            if response.status_code == 200:
                sequential_success += 1
            else:
                sequential_errors.append(f"http_{response.status_code}")

        concurrent_durations: list[float] = []
        concurrent_errors: list[str] = []
        concurrent_success = 0

        def one_request(_index: int = 0) -> tuple[float, int]:
            started = time.perf_counter()
            response = client.post(
                "/api/v1/workflow/recommend",
                json={
                    "user_id": "u-demo-001",
                    "scene": "home",
                    "num_items": 2,
                    "context": {"keywords": ["python"]},
                },
            )
            return (time.perf_counter() - started) * 1000, response.status_code

        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            for duration, status in pool.map(one_request, range(iterations)):
                concurrent_durations.append(duration)
                if status == 200:
                    concurrent_success += 1
                else:
                    concurrent_errors.append(f"http_{status}")

    return (
        _summary(
            label="offline_workflow_sequential",
            durations=sequential_durations,
            successes=sequential_success,
            failures=len(sequential_durations) - sequential_success,
            errors=sequential_errors,
        ),
        _summary(
            label="offline_workflow_concurrent",
            durations=concurrent_durations,
            successes=concurrent_success,
            failures=len(concurrent_durations) - concurrent_success,
            errors=concurrent_errors,
        ),
    )


def _health_benchmark(iterations: int, settings: Settings) -> dict[str, Any]:
    app = create_app(settings)
    durations: list[float] = []
    errors: list[str] = []
    successes = 0
    with TestClient(app) as client:
        for _ in range(iterations):
            started = time.perf_counter()
            response = client.get("/health")
            durations.append((time.perf_counter() - started) * 1000)
            if response.status_code == 200:
                successes += 1
            else:
                errors.append(f"http_{response.status_code}")
    return _summary(
        label="health_check",
        durations=durations,
        successes=successes,
        failures=len(durations) - successes,
        errors=errors,
    )


def _mcp_benchmark(iterations: int, concurrency: int, settings: Settings) -> dict[str, Any]:
    resources = build_phase4_resources(settings, MockLLMProvider())
    server = build_mcp_server(settings, resources=resources)

    async def one_call() -> tuple[float, int]:
        started = time.perf_counter()
        result = await server.call_tool(
            "search_catalog",
            {"query": "python", "limit": 2},
        )
        structured = result[1] if isinstance(result, tuple) and len(result) > 1 else {}
        ok = bool(isinstance(structured, dict) and structured.get("success"))
        return (time.perf_counter() - started) * 1000, 200 if ok else 500

    async def run() -> list[tuple[float, int]]:
        semaphore = asyncio.Semaphore(concurrency)

        async def guarded() -> tuple[float, int]:
            async with semaphore:
                return await one_call()

        return await asyncio.gather(*(guarded() for _ in range(iterations)))

    results = asyncio.run(run())
    durations = [item[0] for item in results]
    successes = sum(1 for item in results if item[1] == 200)
    return _summary(
        label="mcp_search_catalog_concurrent",
        durations=durations,
        successes=successes,
        failures=len(results) - successes,
        errors=[] if successes == len(results) else ["mcp_call_failed"],
    )


def _store_benchmark(iterations: int, concurrency: int) -> dict[str, Any]:
    store = InMemoryTraceStore(max_entries=max(1000, iterations * 2))
    recorder = TraceRecorder(store)
    started = time.perf_counter()

    def write_trace(index: int) -> None:
        trace = recorder.start_agent(
            agent_name="benchmark",
            request_id=f"bench-{index}",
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

    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        list(pool.map(write_trace, range(iterations)))
    duration = (time.perf_counter() - started) * 1000
    return _summary(
        label="trace_store_concurrent_write",
        durations=[duration / iterations] * iterations if iterations else [],
        successes=store.count(),
        failures=max(0, iterations - store.count()),
        errors=[],
    )


def _approval_benchmark() -> dict[str, Any]:
    store = InMemoryApprovalStore(ttl_seconds=1800, reviewer_ids={"demo-reviewer"})
    request = store.create(
        workflow_id="benchmark-approval",
        request_type="marketing_release",
        target_id="p-001",
        reason="benchmark",
        proposed_action="publish_marketing_copy",
    )

    def decide() -> str:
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
        outcomes = list(pool.map(lambda _: decide(), range(2)))
    successes = outcomes.count("approved")
    failures = outcomes.count("conflict")
    return _summary(
        label="approval_concurrent_transition",
        durations=[0.0, 0.0],
        successes=successes,
        failures=failures,
        errors=[] if successes == 1 and failures == 1 else ["unexpected_race"],
    )


def run_benchmarks(
    *,
    iterations: int = 10,
    concurrency: int = 4,
) -> dict[str, Any]:
    """Run the local benchmark suite and return JSON-serializable results."""
    settings = _settings(iterations)
    health = _health_benchmark(iterations, settings)
    sequential, concurrent = _workflow_benchmark(iterations, concurrency, settings)
    mcp = _mcp_benchmark(iterations, concurrency, settings)
    trace = _store_benchmark(iterations, concurrency)
    approval = _approval_benchmark()
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "iterations": iterations,
        "concurrency": concurrency,
        "provider": "mock",
        "external_services": False,
        "note": "Local process benchmark only; not a production SLA.",
        "checks": [health, sequential, concurrent, mcp, trace, approval],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run offline local benchmarks.")
    parser.add_argument("--iterations", type=int, default=10, choices=range(1, 101))
    parser.add_argument("--concurrency", type=int, default=4, choices=range(1, 17))
    args = parser.parse_args()
    report = run_benchmarks(iterations=args.iterations, concurrency=args.concurrency)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
