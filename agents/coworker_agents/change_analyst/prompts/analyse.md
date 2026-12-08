---
id: change_analyst.analyse
version: 1.1.0
---
# Task: analyse a change request to a released application

The application below is already built, tested and released. A user has asked for a change. Analyse the impact and break the change into work for the delivery team, as a change analyst would before the work is approved.

## Rules
- Keep the change as small as the request allows; do not redesign what already works.
- `stories`: new user stories for the change. If an existing story's behaviour changes, return it again with the SAME key and its updated wording (it becomes a new version). New stories use the next free keys listed below.
- `acceptance_criteria`: testable criteria for every new or changed story (at least one each), keys `AC-<story number>-<n>`; for revised stories keep numbering consistent and do not reuse a key for a different meaning.
- `requirements`: only genuinely new requirements (next free keys below); otherwise leave empty and reference existing requirements from the stories.
- `tasks`: engineering tasks (kind `implementation`) with next free `TASK-nnn` keys, each tracing to the stories, with `assignee_ref` set to an AGT key of an engineering agent from the team, `milestone` "Change: {{ change.title }}" and `milestone_order` {{ milestone_order }}, dependencies on each other as needed. Each description must name the backend modules/routes and frontend pages to change. Do not create scaffold tasks.
- Stories must belong to an existing feature (`feature_ref`) and trace to existing or new requirements.
- `impact_notes`: which existing parts of the application are affected. `regression_scope`: what must be re-tested besides the change.
- `risk`: low, medium or high with a realistic view of regression danger.

{% if change.kind == "defect_fix" %}
## This is a BUG REPORT: fix the cause, prove it with a test
- The user reports behaviour that is wrong. Read the repository files below and decide the most likely ROOT CAUSE (name the module, route or component); the tasks must fix that cause, not hide the symptom.
- Write one story whose acceptance criteria state the CORRECT behaviour in a way a test can check, including the exact situation from the report ("when ... then ..."); QA turns these into regression tests that fail before the fix and pass after it.
- In every task description include: what the user saw, what was expected, the suspected cause and the files to change. Keep the fix minimal and do not change unrelated behaviour.
{% elif change.kind == "code_improvement" %}
## This is a CODE IMPROVEMENT: better code, same behaviour unless the request says otherwise
- Typical goals: readability and structure, performance, validation and error handling, security hardening, removing duplication.
- Existing behaviour must not change unless the request asks for it: say in `regression_scope` that ALL existing tests must keep passing, and add acceptance criteria that verify the improvement itself where it is testable (for example the new validation message or the faster query path).
- Name the modules to improve in each task description and keep the change as small as the goal allows.
{% endif %}

## Next free keys
{{ next_keys }}

## Change request
- Title: {{ change.title }}
- Type: {{ change.kind }}
- Description: {{ change.description }}

## Delivery team (assign tasks to engineering agents)
{{ team }}

## Current requirements, stories and acceptance criteria
{{ requirements }}

## Current design (data model, API, workflow)
{{ architecture }}

## Existing tasks (keys already used)
{{ existing_tasks }}

## Repository files
{{ file_tree }}
{% if feedback %}

## Reviewer feedback to address
{{ feedback }}
{% endif %}
