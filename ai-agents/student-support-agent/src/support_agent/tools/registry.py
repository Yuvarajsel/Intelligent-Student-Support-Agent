"""Tool definitions, the registry and the context passed to every tool."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from support_agent.campus_data import CampusData
    from support_agent.logs.trace import TurnTrace
    from support_agent.memory.session import Session
    from support_agent.memory.store import MemoryStore
    from support_agent.rag.retriever import Retriever


@dataclass
class ToolContext:
    """Everything a tool may use. `student_id` is the signed-in student."""

    student_id: str
    campus: CampusData
    memory: MemoryStore
    retriever: Retriever
    today: date
    session: Session | None = None
    trace: TurnTrace | None = None


Handler = Callable[[ToolContext, dict[str, Any]], dict[str, Any]]


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Handler
    requires_approval: bool = False

    def schema(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "parameters": self.parameters}


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> Tool:
        if tool.name in self._tools:
            raise ValueError(f"Tool {tool.name!r} is already registered")
        self._tools[tool.name] = tool
        return tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return list(self._tools)

    def schemas(self, names: list[str] | None = None) -> list[dict[str, Any]]:
        selected = self._tools.values() if names is None else (
            self._tools[n] for n in names if n in self._tools
        )
        return [tool.schema() for tool in selected]
