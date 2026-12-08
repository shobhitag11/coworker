"""Change Analyst: impact analysis and work breakdown for a change request."""

from __future__ import annotations

from typing import Any

from coworker_contracts.team import ChangeAnalysis

from ..base import AgentResult, BaseAgent


class ChangeAnalystAgent(BaseAgent):
    capability = "change_analyst"

    def analyse(self, *, variables: dict[str, Any], input_refs: list[dict[str, Any]]) -> AgentResult[ChangeAnalysis]:
        return self._call("change_analyst/prompts/analyse.md", ChangeAnalysis, variables=variables,
                          input_refs=input_refs)
