# ADR-006: Sandbox (container parts superseded by ADR-014) and approved stack for generated applications

- Status: Accepted for the MVP; the generated-app stack is superseded by ADR-010 (FastAPI + React)
- Date: 2026-11-27

## Context
README sections 7 and 10 require ephemeral, isolated containers with resource,
time, filesystem and network restrictions, and an approved technology
catalogue for the Solution Architect.

## Decision
* Run every build/test step in a new Docker container (`--network none`,
  limits, read-only root, dropped capabilities, non-root, timeout).
* The sandbox image contains a fully pinned dependency set
  (`infra/toolchain/requirements.lock`) which is also the
  dependency allowlist enforced by the QA gate.
* The technology catalogue (`templates/architecture/technology-catalogue.yaml`)
  lists only what the sandbox can build and test offline: Python 3.11,
  FastAPI, Jinja2 server-rendered UI, SQLAlchemy, SQLite/PostgreSQL, pytest,
  ruff, bandit. One scaffold template: `python-fastapi-service`.

## Consequences
Generated applications cannot pull arbitrary packages. Supporting another
language means adding a sandbox image, catalogue entries and a scaffold
template. Shared environments should replace Docker with a stronger isolation
runtime behind the `SandboxRunner` protocol.
