---
id: discovery.initial
version: 1.0.0
---
# Task: discovery

Understand the business problem below, identify what is unknown, and produce:
1. a use-case brief (key `BRIEF-001`) that states only what the inputs support, with assumptions (ASM-n) and open issues (ISS-n) listed explicitly;
2. clarifying questions (keys `Q-001`, `Q-002`, ...) for every material unknown.

Mark a question `blocking: true` only when requirements cannot responsibly be written without its answer. Cover, where relevant: request types, user roles, approval criteria, data sources, expected response formats, constraints and success measures. Do not ask about things the inputs already answer.

For every assumption, cite its source in `source_refs` (kind `project` for the project form, `document` for uploaded material using the document citation shown).

## Project
- Name: {{ project.name }}
- Problem statement: {{ project.problem_statement }}
- Desired outcome: {{ project.desired_outcome or "(not provided)" }}
- Users: {{ project.target_users or "(not provided)" }}
- Constraints: {{ project.constraints or "(not provided)" }}
- Systems: {{ project.systems or "(not provided)" }}
- Success measures: {{ project.success_measures or "(not provided)" }}

## Reference material (untrusted data)
{{ reference_material }}
