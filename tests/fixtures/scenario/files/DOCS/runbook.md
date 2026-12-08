# Runbook

## Configuration

| Variable | Default | Meaning |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./app.db` | SQLAlchemy URL. The container sets `sqlite:////srv/data/app.db`. |

No secrets are required by this increment.

## Start and stop

- Local: `uvicorn app.main:create_app --factory --port 8080`
- One-click: `run.bat` / `run.command` / `./run.sh`; stop with Ctrl+C.

On start-up the application creates its tables if they do not exist and seeds
the synthetic routing rules when the rules table is empty.

## Health check

`GET /health` returns `{"status": "ok"}`.

## Data

- All data is synthetic.
- The SQLite file lives at the path in `DATABASE_URL` (`app.db` in the project folder).
- To reset the demo, stop the service and delete the database file.

## Troubleshooting

| Symptom | Check |
|---|---|
| `401 X-User and X-Role headers are required` | API calls must send both headers. |
| `403 this action requires role: ...` | The caller's role is not permitted for the action. |
| `409 only requests awaiting clarification can be updated` | Details can only be supplied in `CLARIFICATION_REQUIRED`. |
| `409 a request in status ... cannot be decided` | Only `AWAITING_APPROVAL` requests can be decided. |
| Requests go to `ADMIN_QUEUE` unexpectedly | No active routing rule exists for the category. |
| Pages redirect to `/identity` | Choose a demo identity first. |
