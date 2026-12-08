# Evaluation plan

README section 11 separates platform quality from pilot business outcomes;
README section 12 lists the test levels. This document maps both to what is
implemented.

## 1. Co-worker metrics (computed by `GET /api/projects/{id}/metrics`)

| README 11 metric | Implementation |
|---|---|
| Requirement completeness | Discovery and requirements validators (blocking findings) and the evaluation harness's coverage scores |
| Story acceptance rate | % of stories with no human-authored version |
| Traceability coverage | requirements with stories, stories with ACs, ACs with tests, in-scope ACs passing |
| Plan coverage | % of stories with at least one task |
| Build success rate | % of BUILD gate evaluations that passed |
| Test pass rate | passed / (passed + failed + errors) in the latest TestExecution |
| Defect escape rate | Not computed: requires defects found after a gate, which the MVP does not capture |
| Human intervention rate | approval decisions, changes requested, rejections, artefact edits |
| Cost and latency | model calls, prompt/completion tokens and model latency per capability; elapsed seconds per stage |
| Security findings | blocking SAST, secret and dependency findings in the latest QA gate |

## 2. Pilot business metrics

Time to triage, assignment, turnaround, clarification rate, backlog/ageing,
first-time-right, approval cycle time and satisfaction belong to the
*generated* Data Request Management application in production use. Numeric
targets must be set only after a manual baseline (README 11); none are set here.

## 3. Test levels (README 12)

| Level | Location | What it covers |
|---|---|---|
| Unit | `tests/unit` | state machine, validators, file-change policy, scans and parsers, secret/injection detection, gateway, ingestion/retrieval, artefact store, git adapter, sandbox flags |
| Contract | `tests/unit/test_contracts.py` | exported JSON Schemas match code; every recorded response satisfies its contract |
| Workflow | `tests/integration` | happy path; discovery blocking; changes requested; rejection; role enforcement; edit/stale approval; blocking validation; transient retries; persistent failure and retry; invalid model output; unsafe/secret change sets; QA fix loop and exhaustion; cancel; pause/resume |
| Generated code | `tests/end_to_end` (local toolchain) | an autonomous build of the fixture app: React production build, lint/SAST/secret/dependency gates and 11 acceptance tests in the sandbox; release archive; API docs from real OpenAPI; live preview answering HTTP |
| Security | `tests/security` | authn/z, isolation, upload policy, injection flags, evidence confinement, audit redaction |
| LLM evaluation | `tests/evaluations` + `scripts/run_evaluations.py` | schema validity, question-category coverage, story/AC coverage, source-reference validity, blocking findings, first-increment coverage |
| Human acceptance | manual | business owner, architect, engineer, QA and end-user review of the pilot (README 12.7) |

Run: `make test` (all), `make test-fast` (no sandbox tests), `make evaluate`.

## 4. LLM evaluation harness

Dataset: `tests/evaluations/datasets/data-request-management.yaml`, with
expected outcomes taken from README sections 3 and 14 and thresholds.

```bash
make evaluate    # runs the dataset against the configured model (OpenAI)
```

The report (`var/evaluations/report.json`) lists scores, missing expected
items, invalid source references and every call's template version, model,
tokens and latency. Use it to compare model and prompt versions before
changing the configured provider. Consistency across repeated runs can be
assessed by running the harness several times and comparing reports; the
harness does not do this automatically.
