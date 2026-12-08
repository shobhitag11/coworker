# ADR-001: Repository layout and runtime stack

- Status: Accepted for the MVP (subject to EY/client platform approval, README section 7)
- Date: 2026-11-27

## Context
README section 9 suggests a monorepo with `apps/`, `services/`, `agents/`,
`contracts/`, `integrations/`, `templates/`, `pilots/`, `infra/`, `tests/`.
README section 7 lists React/Next.js + TypeScript, Python + FastAPI and
PostgreSQL as candidates.

## Decision
* Follow the suggested layout. Each Python area is an importable package
  (`coworker_api`, `coworker_orchestrator`, ...); one `pyproject.toml` packages
  them (hatch `packages` + `dev-mode-dirs`) and `uv` manages the environment.
* Add `services/core` for code shared by the API and worker (settings,
  persistence, object store, audit, content safety) so neither imports the other.
* Agents live in one package, `agents/coworker_agents/<capability>/` (Python
  module names cannot contain hyphens).
* Web: Next.js 15 (App Router) + TypeScript with plain CSS. Backend: Python
  3.11, FastAPI, SQLAlchemy 2, Alembic, PostgreSQL 16 (SQLite in tests).

## Consequences
Single dependency set and test run; packages can be split later without
changing imports.
