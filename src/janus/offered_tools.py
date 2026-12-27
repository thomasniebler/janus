"""The tools a running chat reply offers its model, which ``request_tools`` can extend while it runs."""

from __future__ import annotations

import threading
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from langchain_core.runnables import RunnableLambda
from langchain_core.tools import BaseTool


class OfferedTools:
    """The tools a running chat reply offers its model; ``request_tools`` can add left-out ones to it.

    ``left_out`` are the built, gated and traced tools of the step's authorized but unselected toolboxes
    (``PreparedStep.left_out_tools``). The model sees them only once :meth:`add` ran. The agent loop
    knows them from the start, because it fixes its tools when it starts.
    """

    def __init__(self, tools: Sequence[BaseTool], left_out: Mapping[str, Sequence[BaseTool]]) -> None:
        """Start with ``tools`` offered and ``left_out`` (by toolbox id) held back."""
        self._offered = list(tools)
        self._left_out = {tool_id: list(tools) for tool_id, tools in left_out.items()}
        self._lock = threading.Lock()

    def current(self) -> list[BaseTool]:
        """Return the tools the next model call is offered."""
        with self._lock:
            return list(self._offered)

    def every(self) -> list[BaseTool]:
        """Return the offered tools and the ones held back."""
        with self._lock:
            return [*self._offered, *(tool for tools in self._left_out.values() for tool in tools)]

    def include(self, tools: Iterable[BaseTool]) -> None:
        """Offer further tools that belong to no toolbox (``request_tools`` itself)."""
        with self._lock:
            self._offered.extend(tools)

    def add(self, tool_ids: Iterable[str]) -> list[str]:
        """Offer the held-back toolboxes ``tool_ids``; returns the names of the tools that came with them."""
        with self._lock:
            added = [tool for tool_id in tool_ids for tool in self._left_out.pop(tool_id, [])]
            self._offered.extend(added)
        return [tool.name for tool in added]

    def model(self, llm: Any) -> _GrowingToolModel:
        """Return ``llm`` for ``create_tool_calling_agent``, bound to :meth:`current` at every model call."""
        return _GrowingToolModel(llm, self)


@dataclass(frozen=True)
class _GrowingToolModel:
    llm: Any
    offered: OfferedTools

    def bind_tools(self, _tools: Sequence[BaseTool]) -> RunnableLambda:
        """Bind late: the lambda returns the bound model, which LangChain then runs (and streams)."""
        return RunnableLambda(lambda _messages: self.llm.bind_tools(self.offered.current()))


__all__ = ["OfferedTools"]
