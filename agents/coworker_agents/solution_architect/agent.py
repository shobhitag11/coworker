"""Solution Architect capability: architecture, components, data model, API
contracts, workflow and ADRs, restricted to the approved technology catalogue."""

from __future__ import annotations

from typing import Any

from coworker_contracts.capabilities import ArchitecturePackage

from ..base import AgentResult, BaseAgent


class SolutionArchitectAgent(BaseAgent):
    capability = "solution_architect"

    def generate(self, *, requirements: str, catalogue: str, constraints: str, previous: str | None,
                 feedback: str | None, input_refs: list[dict[str, Any]]) -> AgentResult[ArchitecturePackage]:
        return self._call(
            "solution_architect/prompts/generate.md", ArchitecturePackage,
            variables={"requirements": requirements, "catalogue": catalogue, "constraints": constraints,
                       "previous": previous, "feedback": feedback},
            input_refs=input_refs,
        )
