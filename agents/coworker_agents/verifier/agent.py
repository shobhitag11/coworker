"""End-to-end verification capability: exercises the running application like a user and reports what works."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from ..base import AgentTool, BaseAgent, ToolLoopResult

PROGRESS = frozenset({"http_request", "report_check", "finish"})


class VerifierAgent(BaseAgent):
    capability = "testing"

    def verify(self, *, variables: dict[str, Any], tools: list[AgentTool], input_refs: list[dict[str, Any]],
               max_turns: int, on_thought: Callable[[str], None] | None = None) -> ToolLoopResult:
        return self._tool_loop("verifier/prompts/verify.md", variables=variables, tools=tools, input_refs=input_refs,
                               max_turns=max_turns, on_thought=on_thought, progress_tools=PROGRESS)
