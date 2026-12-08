# Coding standards for generated applications

Supplied to the Engineering capability with every task (README section 5.2).

## Backend (`backend/`, Python 3.11, FastAPI)
1. `app.main:create_app()` builds the app; register routers before `_mount_frontend(...)`. All routes under `/api`.
2. Configuration only from environment variables (`app/config.py`); never hard-code credentials, hosts or tokens.
3. SQLAlchemy 2.0 ORM (`Mapped`/`mapped_column`); create tables at start-up; no string-built SQL.
4. Pydantic models for every request and response body; return meaningful status codes (400/403/404/409/422).
5. Business rules in `app/services/`; routers stay thin.
6. Where the use case has roles, check them server-side on state-changing endpoints (a simple `X-User`/`X-Role` header scheme is acceptable for the demo).
7. Record an audit/history entry for state changes that matter to users.
8. Seed realistic synthetic data on first start so the UI is not empty.
9. Type hints on public functions; module docstrings.

## Frontend (`frontend/src/`, React 19 + TypeScript + Vite)
1. Function components and hooks; react-router-dom for navigation; `api.ts` for all HTTP calls (relative `/api/...`).
2. Strict TypeScript: declare interfaces for API data; no unused variables or parameters; no `any` unless unavoidable.
3. Every user journey in the acceptance criteria must be possible from the UI: lists, detail views, create/edit forms with validation messages, and clear success/error feedback.
4. Clean, responsive layout with plain CSS in `styles.css` (no CSS frameworks are installed). Accessible labels on form controls.
5. Show loading and empty states.
