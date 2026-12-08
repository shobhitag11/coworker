# ADR-012: Change management for released applications

- Status: Accepted
- Date: 2026-11-27

## Context
Users need to modify an already built application safely, with every change tracked and the earlier
version preserved.

## Decision
* A **change request** is a ticket of type `change` (`POST /api/projects/{id}/changes`) allowed
  when the project is RELEASE_READY or CLOSED. It starts a new **increment** (`0.<n>.0`).
* The **Change Analyst** studies the released requirements, design, tasks and file list and returns
  a `ChangeAnalysis`: summary, type, risk, impact notes, regression scope, new or revised stories
  and acceptance criteria, and tasks assigned to engineering agents. Deterministic validation
  (`validate_change`) checks references, key collisions (a new item may never overwrite an existing
  one), traceability and acyclic dependencies.
* The analysis goes through the `CHANGE_IMPACT` gate (product owner, or automatic in autonomous
  mode when validation passes; one automatic revision otherwise).
* The change is built on `coworker/increment-<n>` cut from `main`. **QA keeps the existing
  acceptance suite as the regression suite**, adds tests only for the new criteria, and every test
  case must pass. CODE_MERGE and RELEASE gates apply as for the first build.
* Each release is **tagged** (`v0.<n>.0`); earlier versions remain downloadable
  (`GET /download?version=0.1.0`), the release history is listed (`GET /releases`) and the change
  ticket records the analysis, task tickets, commits, tests and the version it shipped in.

## Consequences
Rollback is "run the earlier version's bundle". The project state machine allows
RELEASE_READY/CLOSED -> PLANNING for this purpose. Changes are sequential: one active change per
project.

## Addendum: bug fixes, improvements and the download gate
* Change kinds now include `defect_fix` (bug report) and `code_improvement` (same behaviour, better code). The Change
  Analyst prompt (v1.1.0) tells it to name the root cause of a bug, write acceptance criteria that state the correct behaviour
  so QA's regression test fails before the fix and passes after it, and, for improvements, to keep all existing tests passing.
* `GET /releases/{version}/changes` shows the files and patch between a version and the one before it.
* The latest code can be downloaded only when `download_readiness` is true (released, all tests passing, all gates passing, no
  open defects); the API refuses with the reasons otherwise. Tagged older versions remain downloadable.
