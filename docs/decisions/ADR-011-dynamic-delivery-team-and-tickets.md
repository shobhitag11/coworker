# ADR-011: A delivery team designed per use case, working from tickets

- Status: Accepted
- Date: 2026-11-27

## Context
A fixed set of capabilities (analyst, architect, planner, ...) does not reflect how a delivery
organisation staffs different use cases, and gave no shared work record. The product should work
like a real organisation: a team sized and shaped for the use case, planned work in a ticketing
tool, hand-offs between people, reviews by specialists.

## Decision
* **Team formation first.** For every project the *Delivery Lead* capability reads the use case
  and returns a `TeamPlan`: the agents (name, role, persona, responsibilities, skills) and the
  kickoff backlog for every phase (title, description, *how*, definition of done, assignee,
  dependencies). The number and kind of agents is decided by the model per use case; nothing in
  the platform fixes it. A validator only requires coverage: a `delivery`, `analysis`,
  `architecture`, `engineering` and `testing` agent, valid assignees and dependencies, and tickets
  in every phase. One automatic correction is attempted before the project is blocked.
* **Capability mapping.** Each agent has a `capability` telling the platform how its work runs:
  the stage handlers execute the work "as" the matching team member (their persona is added to the
  system prompt; engineering tasks run as the engineer the ticket is assigned to); `specialist`
  agents (security, UX, governance, domain experts, ...) review work products at the requirements,
  design and build checkpoints and leave comments and recommendations.
* **Tickets** (`tickets`, `ticket_comments`, `ticket_events`): epics per phase, kickoff stories and
  tasks, a task ticket per planner task (assigned to an engineer, linked to commits), bug tickets
  raised by QA against the engineer who built the failing feature, and change tickets. Workflow:
  BACKLOG -> TODO -> IN_PROGRESS -> IN_REVIEW -> DONE (BLOCKED, CANCELLED). Status is driven by the
  pipeline so the board is trustworthy; people comment, reassign and re-prioritise. Every field
  change, status move and commit link is written to the ticket's change log.
* **Interactions are real, not scripted prose.** Hand-off comments are written from recorded
  results (artefacts produced, commits, test counts); QA to Engineering bug routing follows the
  failing test case -> story -> task -> assignee; specialist recommendations are passed to the
  planner and to engineers as guidance in their prompts.

## Consequences
More model calls (team formation, specialist reviews) in exchange for traceable ownership. The team
is a *persona layer over the platform's executors*, not independent autonomous services: a specialist
cannot write code. Tickets cannot be dragged between columns by hand.
