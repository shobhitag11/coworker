---
id: planner.generate
version: 3.0.0
---
# Task: delivery plan

Decompose the approved solution into sequenced engineering tasks (`TASK-nnn`).

Rules that will be validated automatically:
- every task traces to at least one user story (`story_refs`) or, for technical tasks, to an ADR or non-functional requirement (`technical_refs`);
- every user story has at least one task, otherwise list it in `stories_without_tasks` with a reason;
- `depends_on` references existing task keys and contains no cycles;
- the first task is a `scaffold` task with `scaffold_template` set to an approved template id: {{ scaffold_templates }};
{% if autonomous %}- this is an autonomous build: plan ONE milestone (`milestone_order` 1) that delivers every `must` and `should` story end to end; put only `could`/`wont` stories in later milestones or in `stories_without_tasks`;
{% else %}- group tasks into milestones; `milestone_order` 1 is the first increment to be built. Keep the first increment to a coherent vertical slice that can be built and tested end to end;
{% endif %}- prefer 3-8 implementation tasks for the first milestone, each a complete vertical feature (backend API + frontend page) rather than separate "backend" and "frontend" tasks;
- estimates are in story points (1-13);
{% if team %}- every implementation task has `assignee_ref` set to the AGT key of the engineering agent best suited to it (use the team below; spread work sensibly across the engineers);
{% endif %}

Implementation tasks in milestone 1 are executed by the Engineering capability one at a time in dependency order. The stack is fixed (FastAPI backend in `backend/app`, React/TypeScript frontend in `frontend/src`), so each task description must say which backend modules/routes and which frontend pages it creates or changes and which acceptance criteria it satisfies.

{% if team %}## Delivery team
{{ team }}

{% endif %}{% if guidance %}## Specialist recommendations to build into the plan
{{ guidance }}

{% endif %}## Approved requirements package
{{ requirements }}

## Approved architecture package
{{ architecture }}

{% if previous %}
## Previous version (revise it; keep keys stable)
{{ previous }}
{% endif %}
{% if feedback %}
## Reviewer feedback to address
{{ feedback }}
{% endif %}
