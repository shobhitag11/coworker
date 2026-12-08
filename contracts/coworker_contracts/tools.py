"""Tool contracts.

Capabilities never call tools directly. The orchestrator invokes a fixed,
allowlisted set of tools (README section 10: "Allowlisted tools and
destinations; no unrestricted shell or network access"). Each sandbox step
is a named, pre-defined command - not an arbitrary shell string.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel


class SandboxStep(StrEnum):
    """Allowlisted commands that may run inside the isolated sandbox."""

    BUILD = "build"                    # backend import check + frontend typecheck and production build
    BACKEND_BUILD = "backend_build"    # backend syntax and application-factory import only
    FRONTEND_BUILD = "frontend_build"  # frontend typecheck and production build only
    TEST = "test"                      # backend pytest with JUnit XML evidence
    LINT = "lint"                      # ruff static analysis of the backend
    SAST = "sast"                      # bandit security static analysis of backend/app
    OPENAPI = "openapi"                # export the application's real OpenAPI document


class ToolName(StrEnum):
    GIT_INIT = "git.init_repository"
    GIT_CHECKOUT_BRANCH = "git.checkout_branch"
    GIT_COMMIT = "git.commit"
    GIT_MERGE = "git.merge"
    GIT_ARCHIVE = "git.archive"
    SANDBOX_RUN = "sandbox.run"
    SECRET_SCAN = "scan.secrets"  # noqa: S105 - tool name
    DEPENDENCY_CHECK = "scan.dependencies"
    TEMPLATE_SCAFFOLD = "template.scaffold"


class SandboxResult(BaseModel):
    step: SandboxStep
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: int
    timed_out: bool = False

    @property
    def ok(self) -> bool:
        return self.exit_code == 0 and not self.timed_out
