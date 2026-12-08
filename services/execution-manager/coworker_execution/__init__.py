"""Execution manager: sandbox lifecycle, safe file application, scaffolding
and quality/security scans for generated code."""

from coworker_core.settings import Settings

from .file_changes import AppliedChange, UnsafeChangeError, apply_changes, validate_changes
from .sandbox import (
    STEP_COMMANDS,
    LocalSandboxConfig,
    LocalSandboxRunner,
    SandboxRunner,
    SandboxUnavailable,
)
from .scaffold import ScaffoldError, apply_scaffold, available_templates
from .scans import (
    Finding,
    JUnitCase,
    dependency_check,
    frontend_dependency_check,
    load_allowlist,
    parse_bandit,
    parse_junit,
    parse_ruff,
    secret_scan,
)


def build_sandbox(settings: Settings) -> LocalSandboxRunner:
    return LocalSandboxRunner(
        LocalSandboxConfig(
            toolchain=settings.toolchain_dir,
            cpu_seconds=settings.sandbox_cpu_seconds,
            timeout_seconds=settings.sandbox_timeout_seconds,
        )
    )


__all__ = [
    "STEP_COMMANDS",
    "AppliedChange",
    "Finding",
    "JUnitCase",
    "LocalSandboxConfig",
    "LocalSandboxRunner",
    "SandboxRunner",
    "SandboxUnavailable",
    "ScaffoldError",
    "UnsafeChangeError",
    "apply_changes",
    "apply_scaffold",
    "available_templates",
    "build_sandbox",
    "dependency_check",
    "frontend_dependency_check",
    "load_allowlist",
    "parse_bandit",
    "parse_junit",
    "parse_ruff",
    "secret_scan",
    "validate_changes",
]
