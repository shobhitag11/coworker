---
id: engineering.fix
version: 2.0.0
---
# Fix: {{ problem_kind }}

The sandbox reported the problem below for the application on the current branch. Find the root cause and fix it in the application code.

Rules:
- You may write under: {{ allowed_paths | join(", ") }}. Tests in `backend/tests/acceptance/` are the agreed specification: change the application so they pass; you cannot edit them.
- Stack and packages are fixed (FastAPI/SQLAlchemy backend in `backend/`, React/TypeScript/Vite frontend in `frontend/`); do not add dependencies.
- Use `read_file` to inspect the failing code and tests, write fixes with `write_file`, then verify with `run_check` (`backend_tests` for test failures, `build` for build errors) until it passes. Then call `finish`.

## Evidence
{{ evidence }}

## Acceptance criteria in scope
{{ acceptance_criteria }}

## Coding standards
{{ coding_standards }}
