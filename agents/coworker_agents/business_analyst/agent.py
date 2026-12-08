"""Business Analyst capability: requirements, EPICs, features, stories and
acceptance criteria from the approved discovery brief."""

from __future__ import annotations

from typing import Any

from coworker_contracts.capabilities import RequirementsPackage

from ..base import AgentResult, BaseAgent


class BusinessAnalystAgent(BaseAgent):
    capability = "business_analyst"

    def generate(self, *, brief: str, answered: list[dict[str, Any]], reference_material: str,
                 previous: str | None, feedback: str | None,
                 input_refs: list[dict[str, Any]]) -> AgentResult[RequirementsPackage]:
        return self._call(
            "business_analyst/prompts/generate.md", RequirementsPackage,
            variables={"brief": brief, "answered": answered, "reference_material": reference_material,
                       "previous": previous, "feedback": feedback},
            input_refs=input_refs,
        )
