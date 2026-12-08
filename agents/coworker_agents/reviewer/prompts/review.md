---
id: reviewer.review
version: 1.0.0
---
# Task: review as {{ agent.name }} ({{ agent.role }})

You are reviewing work products of the "{{ phase }}" phase from your professional point of view. Your ticket:

**{{ ticket.title }}**
{{ ticket.description }}

How you planned to do it: {{ ticket.approach }}

Definition of done:
{% for item in ticket.definition_of_done %}
- {{ item }}
{% endfor %}

Review the material below against that ticket and your responsibilities. Be specific and practical:
- `verdict`: `approve`, `approve_with_recommendations` or `concerns` (use `concerns` only for issues that would materially harm users, security, compliance or quality).
- `comments`: concrete observations, each with a severity (`blocker`, `major`, `minor`, `praise`). Reference the item (requirement/story/endpoint/file) you mean.
- `recommendations`: actions the team should take in LATER phases (for example "validate the category field against the allowed list", "add a confirmation step before rejecting"). Keep them implementable in a small web application; at most 5.

## Work products to review
{{ material }}
