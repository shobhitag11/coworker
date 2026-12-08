"""Engineering capability: an agentic loop that implements one approved task,
or fixes a build failure / failing tests, using allowlisted tools executed by
the orchestrator (list/read/write files, run sandbox checks, finish)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..base import AgentTool, BaseAgent, ToolLoopResult

#: Tool calls that count as progress; turns with only reads/listings are "idle" (see base._tool_loop).
PROGRESS = frozenset({"write_file", "delete_file", "run_check", "finish"})


class EngineeringAgent(BaseAgent):
    capability = "engineering"

    def implement_task(self, *, variables: dict[str, Any], tools: list[AgentTool], input_refs: list[dict[str, Any]],
                       max_turns: int, on_thought: Callable[[str], None] | None = None) -> ToolLoopResult:
        return self._tool_loop("engineering/prompts/implement_task.md", variables=variables, tools=tools,
                               input_refs=input_refs, max_turns=max_turns, on_thought=on_thought, progress_tools=PROGRESS)

    def fix(self, *, variables: dict[str, Any], tools: list[AgentTool], input_refs: list[dict[str, Any]],
            max_turns: int, on_thought: Callable[[str], None] | None = None) -> ToolLoopResult:
        return self._tool_loop("engineering/prompts/fix.md", variables=variables, tools=tools,
                               input_refs=input_refs, max_turns=max_turns, on_thought=on_thought, progress_tools=PROGRESS)
