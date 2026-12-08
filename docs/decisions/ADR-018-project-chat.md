# ADR-018: Project chat assistant opens changes instead of editing code

Status: accepted

## Context

Users want to report a problem in conversation and have the built application fixed. The platform already has change
tickets, impact analysis, a rework loop with end-to-end verification, release tagging and an audit trail.

## Decision

* The chat assistant is an agent with read-only tools (project code, running app) and one action, `open_change`.
* Fixing is done by the existing change pipeline, so every fix gets the same tests, gates, approvals and version tag.
* Replies run in a background thread outside the job queue; each tool call is stored as a visible step. Role rules are the same
  as for the Request change button.

## Consequences

* A fix is never applied without tests and a recorded ticket; the assistant cannot bypass gates.
* Trying the running app can create sample data in that preview instance.
* Needs a configured live model; without one the chat says it could not answer.
