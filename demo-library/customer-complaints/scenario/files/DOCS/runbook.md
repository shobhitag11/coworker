# Runbook - Customer Complaint Management

## Start

Run the launcher script (`launch.sh` / `launch.bat`) or `uvicorn app.main:create_app --factory --port 8000` from `backend/`.

## Health

`GET /api/health` returns `{"status": "ok"}`.

## Data

The SQLite file named by `DATABASE_URL` (default `./app.db`) holds all data. Delete it to reset to the demo data.

## Troubleshooting

| Symptom | Action |
| --- | --- |
| Blank page | Rebuild the frontend (`npm run build`) so `frontend/dist` exists. |
| 401 from the API | Choose a person in the Signed in as selector. |
| Port in use | Start uvicorn with another `--port`. |
