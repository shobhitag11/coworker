# ADR-007: Local bare git repository as the system of record

- Status: Accepted for the MVP
- Date: 2026-11-27

## Context
The approved source-control system (GitHub Enterprise or Azure DevOps) is an
open decision (README 16). Engineers must review diffs before merge.

## Decision
Each project gets a bare repository (`var/repositories/<key>.git`). All work
happens on `coworker/increment-<n>`; the platform merges to `main` only after
the CODE_MERGE approval, then archives the merged commit for the release
package. Only allowlisted git operations are possible and hooks are disabled.

## Consequences
Diffs, commits and archives are real git artefacts. Pointing `origin` at an
approved remote and opening a pull request instead of merging locally is the
integration step once a provider is approved.
