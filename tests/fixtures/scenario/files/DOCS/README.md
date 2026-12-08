# Data Request Management

A web application that streamlines how authorised business users request data:
a consistent intake form, automatic identification of missing information,
routing to the configured data owner, and controlled approval with a recorded
reason and timestamp.

## Delivered in this increment (milestone 1)

- **Submit a data request (US-001)** - JSON API and web form; every request receives a unique reference (`DR-000001`, ...); requesters see their own requests.
- **Identify missing information (US-002)** - required fields are checked and each missing field is explained; the request stays in `CLARIFICATION_REQUIRED` until the requester supplies the details.
- **Route requests (US-003)** - complete requests are routed by the active rule for their category; categories without a rule go to the `Administrator` queue (`ADMIN_QUEUE`).
- **Approve or reject (US-004)** - only the `approver` role may decide; a reason is mandatory; each decision is timestamped and written to the audit records.

## Run locally

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
uvicorn app.main:create_app --factory --reload --port 8080
```

Open http://localhost:8080, choose a demo identity (for example
`requester.one@example.test` with role `requester`) and submit a request.

`DATABASE_URL` selects the database (default `sqlite:///./app.db`).

## Test

```bash
pytest
ruff check app tests
bandit -r app
```

## One-click start

`run.bat` (Windows), `run.command` (macOS) or `./run.sh` (Linux) install and start the application on
http://localhost:8080; the SQLite file is `app.db` in the project folder.

## Project layout

| Path | Purpose |
|---|---|
| `app/main.py` | Application factory, router registration, rule seeding |
| `app/models.py`, `app/database.py` | ORM models and session handling |
| `app/services/` | Validation/clarification, routing, approvals, audit |
| `app/api/` | JSON API (`/api/requests`, `/api/requests/{reference}/decision`) |
| `app/web/`, `app/templates/`, `app/static/` | Server-rendered pages |
| `app/seed.py` | Synthetic routing rules |
| `tests/` | API and end-to-end tests |
