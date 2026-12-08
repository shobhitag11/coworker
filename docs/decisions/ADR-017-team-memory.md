# ADR-017: Team memory (lessons) instead of an agent framework

Status: accepted

## Context

We want the agents to improve with experience. Frameworks such as AutoGen offer agent memory, but bring their own runtime,
conversation model and dependencies, and the pipeline already has a state machine, job queue, validators and audit trail.

## Decision

* A small `lessons` table plus plain functions in `memory.py`: `learn`, `recall`, `mark_helped`, `as_prompt`.
* Lessons are written only when a fix is verified (the symptom disappears in the next round); they keep the failed attempts.
* Recall is word-overlap ranking, limited to three lessons, injected into the engineer's fix prompt.
* Pin, disable and (admin) delete are exposed in the Team tab and `/api/lessons`.

## Consequences

* "Learning" means recalled experience, not changed model weights. It is visible, editable and auditable.
* Lessons are shared across projects; a wrong lesson can be disabled by any signed-in user.
* Recall can later move to embeddings without changing callers.
