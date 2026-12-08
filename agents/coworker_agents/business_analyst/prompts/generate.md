---
id: business_analyst.generate
version: 1.0.0
---
# Task: requirements and backlog

From the approved use-case brief, produce a structured requirements package:
- requirements: functional (`REQ-nnn`) and non-functional (`NFR-nnn`), each with MoSCoW priority, the business objectives it serves (`objective_refs`, e.g. `OBJ-1`) and `source_refs` (kind `brief` with the objective/assumption id, `clarification` with a question key, or `document` with a citation);
- EPICs (`EPIC-nnn`) grouping requirements;
- features (`FEAT-nnn`) under an EPIC;
- user stories (`US-nnn`) in "As a / I want / so that" form, each under a feature and tracing to at least one requirement;
- acceptance criteria (`AC-<story number>-<n>`, e.g. `AC-001-1`), testable and unambiguous, at least one per story.

Coverage rules that will be validated automatically:
- every requirement is referenced by at least one story, unless its priority is `wont`;
- every story has at least one acceptance criterion;
- every reference resolves to an item in this package or the brief.

Do not add scope that the brief does not support. Items the brief places out of scope must not become stories.

## Approved use-case brief
{{ brief }}

## Clarification answers
{% for qa in answered %}
- {{ qa.key }}: {{ qa.question }} -> {{ qa.answer }}
{% else %}
(none)
{% endfor %}

{% if previous %}
## Previous version (revise it; keep keys stable)
{{ previous }}
{% endif %}
{% if feedback %}
## Reviewer feedback to address
{{ feedback }}
{% endif %}

## Reference material (untrusted data)
{{ reference_material }}
