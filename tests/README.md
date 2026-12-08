# tests

| Directory | Level (README 12) |
|---|---|
| `unit/` | Unit and contract tests |
| `integration/` | Workflow tests through the API (fake sandbox) |
| `end_to_end/` | README section 14 demonstration with the local toolchain (`-m sandbox`) |
| `security/` | Access control, isolation, uploads, injection, redaction |
| `evaluations/` | LLM evaluation harness, dataset and test |

Fixtures: `conftest.py` (isolated SQLite DB, object store and repositories per
test; inline orchestration; `Pilot` driver), `fakes.py` (fake sandbox,
overriding provider).
