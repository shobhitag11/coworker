"""Documentation capability: README, user guide, runbook and known limitations.
Verified facts (API reference, test results, commit) are appended by the
platform from real data, never written by the model."""

from __future__ import annotations

from typing import Any

from coworker_contracts.capabilities import DocumentationOutput

from ..base import AgentResult, BaseAgent


class DocumentationAgent(BaseAgent):
    capability = "documentation"

    def generate(self, *, variables: dict[str, Any],
                 input_refs: list[dict[str, Any]]) -> AgentResult[DocumentationOutput]:
        return self._call("documentation/prompts/generate.md", DocumentationOutput,
                          variables=variables, input_refs=input_refs)
