"""QA capability: test plan, test cases and automated test code. Execution
and evidence collection are performed by the orchestrator in the sandbox."""

from __future__ import annotations

from typing import Any

from coworker_contracts.capabilities import QaOutput

from ..base import AgentResult, BaseAgent


class QaAgent(BaseAgent):
    capability = "qa"

    def generate(self, *, variables: dict[str, Any], input_refs: list[dict[str, Any]]) -> AgentResult[QaOutput]:
        return self._call("qa/prompts/generate.md", QaOutput, variables=variables, input_refs=input_refs,
                          scenario_key="change" if variables.get("change_mode") else None)
