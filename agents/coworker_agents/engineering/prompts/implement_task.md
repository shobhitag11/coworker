---
id: engineering.task
version: 3.0.0
---
# Task {{ task.key }}: {{ task.title }}

You are implementing one task of an approved plan in a repository that already contains earlier tasks' work.

## Stack and layout (fixed - do not change)
- `backend/` - Python 3.11, FastAPI, SQLAlchemy 2, Pydantic 2. Entry point `backend/app/main.py` with `create_app()`. All API routes are under `/api` (keep `/api/health`). Keep `_mount_frontend` in main.py: it serves the built React app.
  - Suggested modules: `app/database.py` (engine/session from `DATABASE_URL`, `create_all` at start-up), `app/models.py`, `app/schemas.py`, `app/services/`, `app/api/<area>.py` routers registered in `create_app()` before `_mount_frontend`.
  - Seed realistic synthetic data on start-up when the database is empty, so the app is useful immediately.
  - Unit tests may go in `backend/tests/unit/` (pytest + `fastapi.testclient.TestClient`; set `DATABASE_URL` to a tmp sqlite file with monkeypatch before `create_app()`).
  - `backend/tests/acceptance/` belongs to the QA capability: do not write there.
- `frontend/` - React 19 + TypeScript + Vite + react-router-dom 7. Entry `frontend/src/main.tsx`, root `frontend/src/App.tsx`, API helper `frontend/src/api.ts` (calls `/api/...`). Put pages in `frontend/src/pages/`, components in `frontend/src/components/`, styles in `frontend/src/styles.css`. TypeScript is strict (`noUnusedLocals`, `noUnusedParameters`).
- Only these packages exist (offline sandbox): backend = fastapi, uvicorn, sqlalchemy, pydantic, jinja2, python-multipart (+ pytest, httpx for tests); frontend = react, react-dom, react-router-dom. Do not import anything else and do not edit requirements files or package.json.
- You may write under: {{ allowed_paths | join(", ") }}.

## How to work
1. `list_files`, then `read_file` what you need (main.py, existing models/routers/pages) before changing anything.
2. Implement the task completely: backend models, schemas, services, API routes AND the frontend pages/components that let users perform the journeys. Write whole files with `write_file`.
3. Run `run_check` with `build` (backend import + frontend typecheck and build). Fix every error and re-run until it passes. If you wrote unit tests, run `backend_tests`.
4. Call `finish` with a short summary of what you implemented and which acceptance criteria it satisfies.

{% if guidance %}## Specialist recommendations from the team (apply where relevant to this task)
{{ guidance }}

{% endif %}## Task
{{ task_json }}

## Acceptance criteria this task must satisfy
{{ acceptance_criteria }}

## User stories
{{ stories }}

## Architecture (data model, API, workflow, components)
{{ architecture }}

## Coding standards
{{ coding_standards }}
