"""Execution trace recording, redaction, bounds, and failure isolation."""

from __future__ import annotations

import secrets
from typing import Any

from agentic_commerce_platform.agents.base import BaseAgent
from agentic_commerce_platform.domain.models import AgentResult
from agentic_commerce_platform.domain.trace_models import AgentExecutionTrace
from agentic_commerce_platform.infrastructure.observability.summaries import (
    summarize_payload,
)
from agentic_commerce_platform.infrastructure.observability.trace_recorder import (
    TraceRecorder,
)
from agentic_commerce_platform.infrastructure.observability.trace_store import (
    InMemoryTraceStore,
)


def test_summary_redacts_secrets_and_bounds_large_values() -> None:
    """Trace summaries never retain API keys/passwords or unbounded lists."""
    secret = secrets.token_urlsafe(24)
    summary = summarize_payload(
        {
            "api_key": secret,
            "nested": {"password": "p", "authorization": "Bearer x"},
            "items": list(range(20)),
            "long": "x" * 500,
        }
    )
    assert summary["api_key"] == "[REDACTED]"
    assert summary["nested"]["password"] == "[REDACTED]"
    assert summary["nested"]["authorization"] == "[REDACTED]"
    assert len(summary["items"]) == 9
    assert summary["long"].endswith("...")


def test_trace_recorder_records_agent_and_tool_calls() -> None:
    """The store retains bounded agent/tool fields after finishing."""
    store = InMemoryTraceStore()
    recorder = TraceRecorder(store)
    trace = recorder.start_agent(
        agent_name="catalog_agent",
        request_id="req-1",
        user_id="u-1",
        input_summary={"query": "python", "api_key": "secret"},
        used_mock_llm=True,
        used_real_llm=False,
    )
    assert trace is not None
    recorder.record_tool_call(
        trace,
        tool_name="search_catalog",
        arguments_summary={"query": "python", "token": "secret"},
        output_summary={"count": 1},
        started_at=trace.started_at,
        ended_at=trace.ended_at,
        latency_ms=2.0,
        status="success",
    )
    recorder.finish_agent(
        trace,
        status="success",
        output_summary={"products": 1},
        latency_ms=3.0,
        warnings=["example_warning"],
        data_source="in_memory",
    )

    stored = store.get(trace.trace_id)
    assert stored is not None
    assert stored.agent_name == "catalog_agent"
    assert stored.input_summary["api_key"] == "[REDACTED]"
    assert stored.tool_calls[0].arguments_summary["token"] == "[REDACTED]"
    assert stored.tool_calls[0].status == "success"
    assert stored.data_source == "in_memory"
    assert stored.used_mock_llm is True
    assert stored.used_real_llm is False


def test_trace_store_is_bounded() -> None:
    """Old traces are evicted predictably."""
    store = InMemoryTraceStore(max_entries=2)
    recorder = TraceRecorder(store)
    for index in range(3):
        trace = recorder.start_agent(
            agent_name="agent",
            request_id=str(index),
            user_id=None,
            input_summary={},
            used_mock_llm=True,
            used_real_llm=False,
        )
        assert trace is not None
        recorder.finish_agent(trace, status="success", output_summary={}, latency_ms=0)
    assert store.count() == 2


class BrokenStore(InMemoryTraceStore):
    """Store that fails writes to prove tracing cannot break business flow."""

    def put(self, trace: AgentExecutionTrace) -> None:
        raise RuntimeError("trace storage unavailable")


class EchoAgent(BaseAgent):
    """Minimal successful agent for failure-isolation tests."""

    async def execute(self, **kwargs: Any) -> AgentResult:
        return AgentResult(agent_name=self.name, success=True, data={"ok": True})


async def test_trace_storage_failure_does_not_break_agent() -> None:
    """A broken trace store yields a normal AgentResult."""
    agent = EchoAgent(name="echo_agent", trace_recorder=TraceRecorder(BrokenStore()))
    result = await agent.run(request={"user_id": "u-1"})
    assert result.success is True
    assert result.data == {"ok": True}
    assert result.trace_id is not None
