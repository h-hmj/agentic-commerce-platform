"""Explicit tool registry with per-agent allowlists."""

from __future__ import annotations

import re
from collections.abc import Iterable

from agentic_commerce_platform.tools.models import BaseTool

__all__ = [
    "ToolNotFoundError",
    "ToolPermissionError",
    "ToolRegistry",
]

_TOOL_NAME = re.compile(r"^[a-z][a-z0-9_]{1,63}$")


class ToolNotFoundError(LookupError):
    """Raised when a requested tool is not registered."""


class ToolPermissionError(PermissionError):
    """Raised when an agent is not allowed to use a registered tool."""


class ToolRegistry:
    """Map tool names to executable instances and enforce allowlists."""

    def __init__(self) -> None:
        """Create an empty registry."""
        self._tools: dict[str, BaseTool] = {}

    def register(self, tool: BaseTool) -> None:
        """Register an executable tool with a validated unique name."""
        definition = tool.definition
        if not _TOOL_NAME.fullmatch(definition.name):
            raise ValueError("tool names must be lowercase snake_case")
        if not definition.allowed_agents:
            raise ValueError("tools must declare at least one allowed agent")
        if definition.name in self._tools:
            raise ValueError(f"tool already registered: {definition.name!r}")
        self._tools[definition.name] = tool

    def get(self, name: str) -> BaseTool:
        """Return a tool instance or raise :class:`ToolNotFoundError`."""
        tool = self._tools.get(name)
        if tool is None:
            raise ToolNotFoundError(f"Tool is not registered: {name!r}")
        return tool

    def ensure_allowed(self, tool: BaseTool, agent_name: str) -> None:
        """Raise when an agent is outside the tool's allowlist."""
        if agent_name not in tool.definition.allowed_agents:
            raise ToolPermissionError(
                f"Agent {agent_name!r} is not allowed to call "
                f"{tool.definition.name!r}."
            )

    def for_agent(self, agent_name: str) -> list[BaseTool]:
        """Return tools available to one agent, sorted by name."""
        return sorted(
            (
                tool
                for tool in self._tools.values()
                if agent_name in tool.definition.allowed_agents
            ),
            key=lambda tool: tool.definition.name,
        )

    def schemas_for_agent(self, agent_name: str) -> list[dict[str, object]]:
        """Return OpenAI-compatible schemas visible to one agent."""
        return [tool.definition.llm_schema() for tool in self.for_agent(agent_name)]

    def names(self) -> Iterable[str]:
        """Return registered tool names."""
        return tuple(sorted(self._tools))
