"""Structured outputs of each capability (README section 5.3).

Models are asked to return JSON matching exactly one of these schemas. The
model gateway validates the response before any capability sees it.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from .artefacts import (
    AcceptanceCriterion,
    ApiSpecification,
    ArchitectureDecisionRecord,
    ArchitectureDocument,
    ClarifyingQuestion,
    ComponentSpecification,
    Contract,
    DataModel,
    EngineeringTask,
    Epic,
    Feature,
    Requirement,
    StoryWithoutTask,
    TestCase,
    TestPlan,
    UseCaseBrief,
    UserStory,
    WorkflowSpecification,
)


class DiscoveryOutput(Contract):
    """Discovery: clarifying questions, use-case brief, assumptions, open issues."""

    brief: UseCaseBrief
    questions: list[ClarifyingQuestion] = Field(default_factory=list)


class RequirementsPackage(Contract):
    """Business Analyst: requirements, EPICs, features, stories, acceptance criteria."""

    requirements: list[Requirement] = Field(min_length=1)
    epics: list[Epic] = Field(min_length=1)
    features: list[Feature] = Field(min_length=1)
    stories: list[UserStory] = Field(min_length=1)
    acceptance_criteria: list[AcceptanceCriterion] = Field(min_length=1)


class ArchitecturePackage(Contract):
    """Solution Architect: architecture, components, data model, API contracts, ADRs."""

    architecture: ArchitectureDocument
    components: list[ComponentSpecification] = Field(min_length=1)
    data_model: DataModel
    api_specification: ApiSpecification
    workflow: WorkflowSpecification
    decisions: list[ArchitectureDecisionRecord] = Field(min_length=1)


class DeliveryPlan(Contract):
    """Planner: tasks, dependencies, sequence, estimates, milestones."""

    tasks: list[EngineeringTask] = Field(min_length=1)
    stories_without_tasks: list[StoryWithoutTask] = Field(default_factory=list)


class FileChange(Contract):
    path: str = Field(min_length=1, max_length=200)
    action: Literal["create", "update", "delete"]
    content: str | None = Field(default=None, description="Full file content for create/update")


class FileChangeSet(Contract):
    """Engineering: code changes for one task or one fix."""

    summary: str
    changes: list[FileChange] = Field(min_length=1)


class QaOutput(Contract):
    """QA: test plan, test cases, and the automated test code that implements them."""

    test_plan: TestPlan
    test_cases: list[TestCase] = Field(min_length=1)
    files: list[FileChange] = Field(min_length=1)


class DocumentationOutput(Contract):
    """Documentation: narrative documents. Facts such as test counts, endpoints
    and commit identifiers are injected by the platform from real data, not
    written by the model (README 5.3: "Must reflect actual implementation")."""

    readme_md: str = Field(min_length=20)
    user_guide_md: str = Field(min_length=20)
    runbook_md: str = Field(min_length=20)
    known_limitations: list[str] = Field(default_factory=list)


from .team import AgentReviewNotes, ChangeAnalysis, TeamPlan  # noqa: E402

CAPABILITY_OUTPUT_MODELS: dict[str, type[Contract]] = {
    "TeamPlan": TeamPlan,
    "AgentReviewNotes": AgentReviewNotes,
    "ChangeAnalysis": ChangeAnalysis,
    "DiscoveryOutput": DiscoveryOutput,
    "RequirementsPackage": RequirementsPackage,
    "ArchitecturePackage": ArchitecturePackage,
    "DeliveryPlan": DeliveryPlan,
    "FileChangeSet": FileChangeSet,
    "QaOutput": QaOutput,
    "DocumentationOutput": DocumentationOutput,
}
