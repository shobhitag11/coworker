# ADR-009: Autonomous builds with automatic gate decisions

- Status: Accepted
- Date: 2026-11-27

## Context
Users want to describe a use case and watch the co-worker build it end to end
in real time. The supervised workflow pauses at six human gates.

## Decision
Projects have `autonomy` = `autonomous` (default for builds started from a use
case) or `supervised`. In autonomous mode every stage still requests its
approval and runs its deterministic validator, then `autonomy.settle_gate`:

* validation passed -> the approval is recorded as APPROVED by the system
  (`decided_by` empty, reason "approved automatically"), artefacts become
  APPROVED/RELEASED and the next stage is scheduled;
* blocking findings -> the stage re-runs once with the findings as feedback;
* still blocking -> the project is BLOCKED for a person to revise or retry.

Discovery records assumptions instead of waiting for answers. The requester
receives every project role so they can intervene if a build blocks.

## Consequences
No human is in the loop by default, which the README approval matrix reserves
for people; this is a deliberate product choice for the build experience, and
every decision remains fully recorded and auditable. Supervised mode remains
available per project ("Pause for my approval at each gate").
