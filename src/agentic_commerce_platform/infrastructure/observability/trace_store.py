"""Process-local trace storage for phase 4.5.

This is intentionally not a distributed observability backend. The store is
bounded and clears on process restart; persistent tracing belongs to a later
phase.
"""

from __future__ import annotations

from collections import OrderedDict
from threading import Lock

from agentic_commerce_platform.domain.trace_models import AgentExecutionTrace

__all__ = ["InMemoryTraceStore"]


class InMemoryTraceStore:
    """Bounded thread-safe trace map with explicit GET semantics."""

    def __init__(self, *, max_entries: int = 500) -> None:
        """Create a store retaining at most ``max_entries`` traces."""
        if max_entries <= 0:
            raise ValueError("max_entries must be positive")
        self._max_entries = max_entries
        self._traces: OrderedDict[str, AgentExecutionTrace] = OrderedDict()
        self._lock = Lock()

    def put(self, trace: AgentExecutionTrace) -> None:
        """Insert or replace a trace and evict the oldest entries."""
        with self._lock:
            self._traces[trace.trace_id] = trace.model_copy(deep=True)
            self._traces.move_to_end(trace.trace_id)
            while len(self._traces) > self._max_entries:
                self._traces.popitem(last=False)

    def get(self, trace_id: str) -> AgentExecutionTrace | None:
        """Return a deep copy of one trace, or ``None`` if absent."""
        with self._lock:
            trace = self._traces.get(trace_id)
            return trace.model_copy(deep=True) if trace is not None else None

    def count(self) -> int:
        """Return the current number of retained traces."""
        with self._lock:
            return len(self._traces)

    def clear(self) -> None:
        """Remove all traces (used by tests and shutdown)."""
        with self._lock:
            self._traces.clear()
