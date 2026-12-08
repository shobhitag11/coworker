"""Contracts for the delivery team, its tickets, specialist reviews and change analysis.

The number and kind of agents is decided per use case by the Delivery Lead
capability; nothing here fixes a team size. Every agent has a ``capability``
that tells the platform how its work is executed:

* delivery      - plans and coordinates (Delivery Lead / Project Manager)
* analysis      - requirements and user stories
* architecture  - solution design
* engineering   - writes and fixes code
* testing       - acceptance tests, quality gates, defects
* documentation - README, guides, runbook
* specialist    - domain/quality experts (security, UX, data privacy, ...) who
                  review the work products and raise recommendations
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from .artefacts import (
    AcceptanceCriterion,
    Contract,
    EngineeringTask,
    Requirement,
    UserStory,
)

AgentCapability = Literal["delivery", "analysis", "architecture", "engineering", "testing", "documentation",
                          "specialist"]
Phase = Literal["discovery", "requirements", "design", "planning", "build", "testing", "release"]
PHASES: tuple[str, ...] = ("discovery", "requirements", "design", "planning", "build", "testing", "release")
REQUIRED_CAPABILITIES = ("delivery", "analysis", "architecture", "engineering", "testing")


class AgentSpec(Contract):
    key: str = Field(pattern=r"^AGT-\d{3}$")
    name: str = Field(min_length=2, max_length=60, description="A person-like name, e.g. 'Maya Chen'")
    role: str = Field(min_length=3, max_length=80, description="Job title, e.g. 'Senior Backend Engineer'")
    capability: AgentCapability
    persona: str = Field(min_length=20, description="How this person works and what they care about, 2-3 sentences")
    responsibilities: list[str] = Field(min_length=1)
    skills: list[str] = Field(default_factory=list)


class KickoffTicket(Contract):
    ref: str = Field(pattern=r"^K\d{1,3}$", description="Local id used for dependencies, e.g. K1")
    phase: Phase
    type: Literal["story", "task"]
    title: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10)
    approach: str = Field(min_length=10, description="How the assignee will do the work, step by step")
    definition_of_done: list[str] = Field(min_length=1)
    assignee: str = Field(pattern=r"^AGT-\d{3}$")
    priority: Literal["highest", "high", "medium", "low"] = "medium"
    depends_on: list[str] = Field(default_factory=list)


class TeamPlan(Contract):
    """Delivery Lead output: the team and the kickoff backlog for every phase."""

    rationale: str = Field(min_length=20, description="Why this team and these roles suit the use case")
    agents: list[AgentSpec] = Field(min_length=4, max_length=14)
    tickets: list[KickoffTicket] = Field(min_length=5)


class ReviewComment(Contract):
    severity: Literal["blocker", "major", "minor", "praise"]
    text: str = Field(min_length=3)


class AgentReviewNotes(Contract):
    """A specialist's review of a work product."""

    verdict: Literal["approve", "approve_with_recommendations", "concerns"]
    summary: str = Field(min_length=10)
    comments: list[ReviewComment] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list, description="Concrete actions for later phases")


class ChangeAnalysis(Contract):
    """Impact analysis and work breakdown for a change request to a built application."""

    summary: str = Field(min_length=10)
    change_type: Literal["enhancement", "defect_fix", "ui_change", "data_change", "configuration"]
    risk: Literal["low", "medium", "high"]
    impact_notes: list[str] = Field(default_factory=list, description="Parts of the application affected")
    regression_scope: str = Field(min_length=5, description="What must be re-tested besides the change itself")
    requirements: list[Requirement] = Field(default_factory=list, description="New requirements only")
    stories: list[UserStory] = Field(min_length=1, description="New stories, or revised ones reusing their key")
    acceptance_criteria: list[AcceptanceCriterion] = Field(min_length=1)
    tasks: list[EngineeringTask] = Field(min_length=1)
