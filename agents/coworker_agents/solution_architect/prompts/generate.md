---
id: solution_architect.generate
version: 2.1.0
---
# Task: solution architecture

Design the application that satisfies the approved requirements. Produce:
- an architecture document (`ARCH-001`) with overview, context, technology choices, security design, deployment view and a Mermaid `flowchart` diagram;
- component specifications (`COMP-nnn`) tracing to requirements;
- one data model (`DM-001`) with entities, typed fields and relationships;
- one API specification (`API-001`); every endpoint lists the roles allowed to call it and the stories it serves;
- one workflow specification (`WF-001`) describing the business state machine and who may trigger each transition;
- architecture decision records (`ADR-nnn`) for each significant choice, including alternatives considered.

The application is always built on the approved full-stack template: a FastAPI + SQLAlchemy backend (all routes under `/api`) and a React + TypeScript + Vite single-page frontend served by the backend. Design within that stack: name the backend modules/routers and the frontend pages in your components, and make the API complete enough for every page.

Constraints that will be validated automatically:
- every `technology_choices[].catalogue_id` must be an id from the approved catalogue below - nothing else may be selected;
- every functional requirement with priority `must` is referenced by at least one component; every non-functional `must` requirement (security, audit, performance, ...) is referenced either by a component or by an ADR whose `requirement_refs` lists it and whose decision explains how it is met;
- every story is served by at least one API endpoint or explicitly covered by a component;
- the design must be buildable and testable inside an offline sandbox that contains only the catalogue's packages.

## Approved technology catalogue
{{ catalogue }}

## Approved requirements package
{{ requirements }}

## Project constraints
{{ constraints or "(none stated)" }}

{% if previous %}
## Previous version (revise it; keep keys stable)
{{ previous }}
{% endif %}
{% if feedback %}
## Reviewer feedback to address
{{ feedback }}
{% endif %}
