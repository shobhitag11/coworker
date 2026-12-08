"""Enumerations shared by every layer of the platform.

These values are persisted in the database and exchanged over the API, so
they must only ever be extended, never renamed.
"""

from __future__ import annotations

from enum import StrEnum


class ProjectState(StrEnum):
    """Project lifecycle states (README section 6, "Example project lifecycle states")."""

    DRAFT = "DRAFT"
    DISCOVERY = "DISCOVERY"
    REQUIREMENTS_REVIEW = "REQUIREMENTS_REVIEW"
    REQUIREMENTS_APPROVED = "REQUIREMENTS_APPROVED"
    ARCHITECTURE_REVIEW = "ARCHITECTURE_REVIEW"
    ARCHITECTURE_APPROVED = "ARCHITECTURE_APPROVED"
    PLANNING = "PLANNING"
    DEVELOPMENT = "DEVELOPMENT"
    QA = "QA"
    RELEASE_REVIEW = "RELEASE_REVIEW"
    RELEASE_READY = "RELEASE_READY"
    CLOSED = "CLOSED"
    # Exceptional states
    BLOCKED = "BLOCKED"
    CHANGES_REQUESTED = "CHANGES_REQUESTED"
    CANCELLED = "CANCELLED"
    FAILED = "FAILED"


class ArtefactType(StrEnum):
    """Core artefact types (README section 6, "Core artefact types")."""

    USE_CASE_BRIEF = "UseCaseBrief"
    REQUIREMENT = "Requirement"
    EPIC = "Epic"
    FEATURE = "Feature"
    USER_STORY = "UserStory"
    ACCEPTANCE_CRITERION = "AcceptanceCriterion"
    ARCHITECTURE_DOCUMENT = "ArchitectureDocument"
    ARCHITECTURE_DECISION_RECORD = "ArchitectureDecisionRecord"
    COMPONENT_SPECIFICATION = "ComponentSpecification"
    DATA_MODEL = "DataModel"
    API_SPECIFICATION = "ApiSpecification"
    WORKFLOW_SPECIFICATION = "WorkflowSpecification"
    ENGINEERING_TASK = "EngineeringTask"
    SOURCE_CHANGE = "SourceChange"
    TEST_PLAN = "TestPlan"
    TEST_CASE = "TestCase"
    TEST_EXECUTION = "TestExecution"
    DEFECT = "Defect"
    RELEASE_PACKAGE = "ReleasePackage"
    RUNBOOK = "Runbook"


class ArtefactStatus(StrEnum):
    """Artefact status. README section 4: the interface must distinguish
    generated, validated, approved, and released artefacts."""

    GENERATED = "GENERATED"
    VALIDATED = "VALIDATED"
    APPROVED = "APPROVED"
    RELEASED = "RELEASED"
    SUPERSEDED = "SUPERSEDED"


class ApprovalGate(StrEnum):
    """Human control points (README section 10, approval matrix)."""

    DISCOVERY_BRIEF = "DISCOVERY_BRIEF"
    REQUIREMENTS_BASELINE = "REQUIREMENTS_BASELINE"
    ARCHITECTURE = "ARCHITECTURE"
    DELIVERY_PLAN = "DELIVERY_PLAN"
    CODE_MERGE = "CODE_MERGE"
    RELEASE = "RELEASE"
    CHANGE_IMPACT = "CHANGE_IMPACT"


class ApprovalStatus(StrEnum):
    PENDING = "PENDING"
    APPROVED = "APPROVED"
    CHANGES_REQUESTED = "CHANGES_REQUESTED"
    REJECTED = "REJECTED"
    SUPERSEDED = "SUPERSEDED"


class ProjectRole(StrEnum):
    """Project-level roles used for RBAC and the approval matrix."""

    PRODUCT_OWNER = "product_owner"
    ARCHITECT = "architect"
    TECHNICAL_LEAD = "technical_lead"
    ENGINEER = "engineer"
    QA = "qa"
    RELEASE_OWNER = "release_owner"
    CONTRIBUTOR = "contributor"
    VIEWER = "viewer"


class Capability(StrEnum):
    """Logical agent capabilities (README section 5.3)."""

    DISCOVERY = "discovery"
    BUSINESS_ANALYST = "business_analyst"
    SOLUTION_ARCHITECT = "solution_architect"
    PLANNER = "planner"
    ENGINEERING = "engineering"
    QA = "qa"
    DOCUMENTATION = "documentation"


class JobType(StrEnum):
    """Units of orchestrated work executed by the worker."""

    TEAM_FORMATION = "team_formation"
    DISCOVERY = "discovery"
    BUSINESS_ANALYSIS = "business_analysis"
    ARCHITECTURE = "architecture"
    PLANNING = "planning"
    CHANGE_ANALYSIS = "change_analysis"
    DEVELOPMENT = "development"
    QA = "qa"
    DOCUMENTATION = "documentation"
    RELEASE_PACKAGING = "release_packaging"


class JobStatus(StrEnum):
    QUEUED = "QUEUED"
    RUNNING = "RUNNING"
    SUCCEEDED = "SUCCEEDED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


class DataClassification(StrEnum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"


class ActorType(StrEnum):
    USER = "user"
    AGENT = "agent"
    SYSTEM = "system"
