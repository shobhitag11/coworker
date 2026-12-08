"""Discovery capability: clarifying questions, use-case brief, assumptions, open issues.

Guardrail (README 5.3): must identify unknowns and must not silently invent
facts - enforced by the prompt rules and by the discovery validator, which
requires every assumption to cite a source.
"""

from __future__ import annotations

from typing import Any

from coworker_contracts.capabilities import DiscoveryOutput

from ..base import AgentResult, BaseAgent


class DiscoveryAgent(BaseAgent):
    capability = "discovery"

    def initial(self, *, project: dict[str, Any], reference_material: str,
                input_refs: list[dict[str, Any]]) -> AgentResult[DiscoveryOutput]:
        return self._call(
            "discovery/prompts/initial.md", DiscoveryOutput,
            variables={"project": project, "reference_material": reference_material},
            input_refs=input_refs,
        )

    def autonomous(self, *, project: dict[str, Any], reference_material: str, feedback: str | None,
                   input_refs: list[dict[str, Any]]) -> AgentResult[DiscoveryOutput]:
        return self._call(
            "discovery/prompts/autonomous.md", DiscoveryOutput,
            variables={"project": project, "reference_material": reference_material, "feedback": feedback},
            input_refs=input_refs,
        )

    def refine(self, *, project: dict[str, Any], current_brief: str, answered: list[dict[str, Any]],
               last_question_key: str, feedback: str | None, reference_material: str,
               input_refs: list[dict[str, Any]]) -> AgentResult[DiscoveryOutput]:
        return self._call(
            "discovery/prompts/refine.md", DiscoveryOutput,
            variables={
                "project": project, "current_brief": current_brief, "answered": answered,
                "last_question_key": last_question_key, "feedback": feedback,
                "reference_material": reference_material,
            },
            input_refs=input_refs,
        )
