"""Delivery Lead: designs the delivery team and kickoff backlog for a use case."""

from __future__ import annotations

from typing import Any

from coworker_contracts.team import TeamPlan

from ..base import AgentResult, BaseAgent


class DeliveryLeadAgent(BaseAgent):
    capability = "delivery_lead"

    def form_team(self, *, project: dict[str, Any], reference_material: str, stack: str, phases: str,
                  feedback: str | None, input_refs: list[dict[str, Any]]) -> AgentResult[TeamPlan]:
        return self._call(
            "delivery_lead/prompts/form_team.md", TeamPlan,
            variables={"project": project, "reference_material": reference_material, "stack": stack,
                       "phases": phases, "feedback": feedback},
            input_refs=input_refs,
        )
