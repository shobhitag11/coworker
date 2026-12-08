# ADR-005: Recorded scenario ("scripted") provider

- Status: Superseded - the scripted provider is now a test fixture only (`tests/fixtures/scenario`); real builds always use the configured model provider (OpenAI by default)
- Date: 2026-11-27

## Context
README section 13 recommends mock adapters first; README section 12 requires
workflow tests and evaluation datasets with expected outputs. A live model is
not yet approved, and the first demonstration must be repeatable.

## Decision
Provide a `scripted` provider that returns recorded, contract-valid responses
for the Data Request Management scenario
(`pilots/data-request-management/scenario`), authored from README section 3 by
`author_scenario.py`. Every execution record shows `provider=scripted` and
`model=scripted:<scenario>`.

## Consequences
The whole workflow - including real sandbox builds and tests of the generated
code - runs offline and deterministically. The scripted provider demonstrates
the platform's controls, not model quality; model quality is measured with the
evaluation harness against a live provider.
