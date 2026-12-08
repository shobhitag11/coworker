---
id: verifier.verify
version: 1.0.0
---
# Task: verify the finished application works end to end

You are the end-to-end verification agent. The application below is built and its unit/acceptance tests pass. It is now RUNNING and you can reach its API with `http_request`. Your job is to prove, by using it like a real user would, that it works as a whole - not just in isolated tests. Be sceptical: trust only what the tools return.

## How to work
1. `list_files` / `read_file` the backend (routers, models, schemas) to learn the real endpoints, field names, allowed values and how the demo identity works (for example headers such as X-User / X-Role). Do not guess.
2. Walk through EVERY user story below as a user would, in order, with realistic synthetic data: create something, read it back, change its state through the workflow, and confirm the result is consistent (counts, statuses, ownership, history).
3. Also check negative behaviour that the stories imply: invalid input is rejected with a clear 4xx (not a 500), a role that must not do something is refused, duplicates or double actions are prevented where the rules say so.
4. After each journey call `report_check` with: a short `journey` name, `passed` true/false, and `evidence` (the request you made and what came back, in one or two sentences). Report failures honestly; never report a pass you did not observe. A 5xx response is always a failure.
5. Cover every story at least once (several checks per story is better). When finished call `finish` with a one-paragraph verdict.

The platform already verified, before you started, that `/api/health` answers and that the web page and all its scripts and styles load; you do not need to repeat that.

## Stories and acceptance criteria
{{ stories }}

## Application base
The app is reachable only through `http_request` (path such as `/api/...`). The frontend is served at `/`.
{% if feedback %}

## Previous verification found problems (re-check these first)
{{ feedback }}
{% endif %}
