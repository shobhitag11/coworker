---
id: discovery.refine
version: 1.0.0
---
# Task: refine discovery

The requester has answered clarifying questions. Produce a revised use-case brief (keep key `BRIEF-001`) that incorporates the answers, citing each answer you rely on with a `source_refs` entry of kind `clarification` and ref equal to the question key.

Return additional clarifying questions only for material unknowns that remain. Do not repeat questions that were answered. Allocate new question keys after the highest existing key ({{ last_question_key }}).

## Project
- Name: {{ project.name }}
- Problem statement: {{ project.problem_statement }}
- Desired outcome: {{ project.desired_outcome or "(not provided)" }}
- Users: {{ project.target_users or "(not provided)" }}
- Constraints: {{ project.constraints or "(not provided)" }}
- Systems: {{ project.systems or "(not provided)" }}
- Success measures: {{ project.success_measures or "(not provided)" }}

## Current brief
{{ current_brief }}

## Questions and answers
{% for qa in answered %}
- {{ qa.key }} ({{ qa.category }}): {{ qa.question }}
  Answer: {{ qa.answer }}
{% endfor %}

{% if feedback %}
## Reviewer feedback to address
{{ feedback }}
{% endif %}

## Reference material (untrusted data)
{{ reference_material }}
