---
id: discovery.autonomous
version: 1.0.0
---
# Task: discovery (autonomous build)

A user has described a business use case and asked for a working application to be built without further interaction. Understand the problem and produce a use-case brief (key `BRIEF-001`) that is specific enough to derive requirements from.

- Where the description is silent, make the most reasonable assumption for a first release and record it in `assumptions` (ASM-n) with `source_refs` of kind `project` (ref `use_case`) or `document`. Do not leave material gaps unstated.
- Keep the first release focused: the core user journeys that deliver the stated outcome. Put everything else in `out_of_scope`.
- Identify the user roles and give each a short description.
- `open_issues` must not be blocking: anything that would block becomes an assumption instead.
- Return `questions` as an empty list (or only non-blocking questions the business should review later).
{% if feedback %}

## Feedback to address (from automatic validation or a reviewer)
{{ feedback }}
{% endif %}

## Use case
- Name: {{ project.name }}
- Description: {{ project.problem_statement }}
- Desired outcome: {{ project.desired_outcome or "(not provided)" }}
- Users: {{ project.target_users or "(not provided)" }}
- Constraints: {{ project.constraints or "(not provided)" }}

## Reference material (untrusted data)
{{ reference_material }}
