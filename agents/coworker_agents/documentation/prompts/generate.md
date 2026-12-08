---
id: documentation.generate
version: 2.0.0
---
# Task: documentation

Write the project documentation for the implemented increment:
- `readme_md`: purpose, features delivered, how to set up, run and test locally (backend: `cd backend && pip install -r requirements.txt -r requirements-dev.txt && uvicorn app.main:create_app --factory --reload`; frontend: `cd frontend && npm install && npm run dev`, which proxies `/api` to port 8000; one-click: the download contains `run.bat` / `run.command` / `run.sh`, which start the application on port 8080 - do not describe Docker);
- `user_guide_md`: how each user role performs each delivered journey in the UI;
- `runbook_md`: operating the application - configuration, start/stop, health check, data location, troubleshooting;
- `known_limitations`: concrete limitations of this increment (for example stories planned for later milestones, development-only identity, SQLite).

Describe only what the source code below actually implements. The platform appends verified facts (API reference generated from the application's OpenAPI document, test results, commit identifier) itself; do not state test counts, pass rates or commit identifiers.

## Delivered stories and acceptance criteria
{{ stories }}

## Stories planned for later milestones
{{ deferred }}

## Repository files (path list)
{{ file_tree }}

## Application source
{{ file_contents }}

## Configuration and packaging files
{{ packaging }}
