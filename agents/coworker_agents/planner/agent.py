"""Planner capability: tasks, dependencies, sequence, estimates and milestones."""

from __future__ import annotations

from typing import Any

from coworker_contracts.capabilities import DeliveryPlan

from ..base import AgentResult, BaseAgent


class PlannerAgent(BaseAgent):
    capability = "planner"

    def generate(self, *, requirements: str, architecture: str, scaffold_templates: str, autonomous: bool,
                 team: str, guidance: str, previous: str | None, feedback: str | None,
                 input_refs: list[dict[str, Any]]) -> AgentResult[DeliveryPlan]:
        return self._call(
            "planner/prompts/generate.md", DeliveryPlan,
            variables={"requirements": requirements, "architecture": architecture,
                       "scaffold_templates": scaffold_templates, "autonomous": autonomous, "team": team, "guidance": guidance,
                       "previous": previous, "feedback": feedback},
            input_refs=input_refs,
        )
