---
id: qa.generate
version: 3.0.0
---
# Task: acceptance test plan and automated tests

Produce a test plan (`TP-001`), test cases (`TC-nnn`) and the pytest code that implements them for the acceptance criteria in scope. These tests are the agreed specification: the Engineering capability must make them pass and cannot edit them.

Rules (validated automatically):
- every acceptance criterion in scope is covered by at least one test case;
- files go in `backend/tests/acceptance/` (repository path, e.g. `backend/tests/acceptance/test_orders.py`); in each test case `test_file` is the path relative to `backend/` (e.g. `tests/acceptance/test_orders.py`) and `test_function` must exist in that file;
- put shared fixtures in `backend/tests/acceptance/conftest.py`: create the app with `from app.main import create_app` after setting `DATABASE_URL` to a sqlite file under pytest's `tmp_path` via `monkeypatch.setenv`, and use `fastapi.testclient.TestClient`;
- test through the HTTP API (`/api/...`) exactly as specified below; use only fields and endpoints present in the application source - read it carefully;
- tests must be deterministic, independent of seed data where possible (create the records they need), and must not use the network;
- test the acceptance criteria as written - do not weaken them to match the implementation.
{% if change_mode %}

## This is a CHANGE to an already released application (increment {{ increment }})
The existing acceptance tests stay in the repository as the regression suite. Write tests ONLY for the acceptance criteria listed below, in NEW files named `backend/tests/acceptance/test_<topic>_v{{ increment }}.py`; do not modify or repeat existing test files, reuse the existing `conftest.py` fixtures (read it). New test case keys start at {{ next_case_key }}.
{% endif %}
{% if feedback %}

## Your previous tests could not run - fix them
{{ feedback }}
{% endif %}

## Acceptance criteria in scope
{{ acceptance_criteria }}

## User stories in scope
{{ stories }}

## API specification and workflow
{{ architecture }}

## Repository files (path list)
{{ file_tree }}

## Application source
{{ file_contents }}
