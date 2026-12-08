"""Specialist reviewer: a team member reviews work products from their expertise."""

from __future__ import annotations

from typing import Any

from coworker_contracts.team import AgentReviewNotes

from ..base import AgentResult, BaseAgent


class ReviewerAgent(BaseAgent):
    capability = "specialist"

    def review(self, *, agent: Any, ticket: Any, phase: str, material: str,
               input_refs: list[dict[str, Any]]) -> AgentResult[AgentReviewNotes]:
        return self._call(
            "reviewer/prompts/review.md", AgentReviewNotes,
            variables={"agent": agent, "ticket": ticket, "phase": phase, "material": material},
            input_refs=input_refs, scenario_key=agent.key,
        )
