"""Phase-seven demo is executable and covers the core data flow."""

from __future__ import annotations

from agentic_commerce_platform.demo import run_demo


def test_demo_runs_offline_and_covers_core_flows(capsys) -> None:
    """The demo uses Mock/in-memory services and prints all major sections."""
    run_demo()
    output = capsys.readouterr().out

    assert "=== health ===" in output
    assert "=== LangGraph five-agent workflow ===" in output
    assert "=== RAG retrieval ===" in output
    assert "=== Tool Calling trace ===" in output
    assert "=== HITL pending ===" in output
    assert "=== LangGraph resume ===" in output
    assert "=== HITL rejection path ===" in output
    assert "=== MCP tools ===" in output
    assert "=== MCP current_user denial ===" in output
    assert "demo complete: offline" in output
    assert "MockLLMProvider" in output
