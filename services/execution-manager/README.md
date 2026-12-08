# services/execution-manager - Sandbox and code safety

`coworker_execution`: `LocalSandboxRunner` (allowlisted steps as limited local processes, no Docker), `apply_changes` (file-change policy), `apply_scaffold` (approved
templates), and scans/parsers for JUnit, ruff, bandit, secrets and the
dependency allowlist. See ADR-006.
