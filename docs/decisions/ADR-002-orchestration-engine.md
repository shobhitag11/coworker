# ADR-002: Database-backed orchestration instead of LangGraph/Temporal

- Status: Accepted for the MVP
- Date: 2026-11-27

## Context
README section 7 lists "LangGraph or Temporal-backed orchestration" and
section 5.4 requires explicit state, checkpoints, retries, approvals,
idempotency, recording and pause/resume/cancel.

## Decision
Implement the workflow as an explicit state machine plus a durable job queue
in PostgreSQL (`jobs` table, `SELECT ... FOR UPDATE SKIP LOCKED`), with one
handler per stage and human gates as `approvals` rows.

## Alternatives
* Temporal: strongest durability, but adds a cluster to operate before hosting
  is approved.
* LangGraph: convenient agent graphs, but the workflow is mostly deterministic
  platform work (git, sandbox, validators) with few model calls.

## Consequences
No extra infrastructure; every state is queryable SQL and auditable. Each job
is one transaction with explicit checkpoints inside long QA stages. Migrating to
Temporal later means wrapping the stage handlers as activities; the state
machine and approvals stay unchanged.
