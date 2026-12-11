# How the Digital Co-worker works

Open [workflow.html](workflow.html) in a browser for the picture. This page explains it in words.

## The idea in one paragraph

You type a use case. The platform creates a **project**, forms a **team of AI personas** (each with a name, role and email),
and runs a fixed **pipeline** that ends in a tested application you can open and download. Each step produces something you
can inspect: a ticket, an artefact (requirements, architecture, plan), a code commit, a test result, an event in the live feed.

## The parts

| Part | Where | What it does |
| --- | --- | --- |
| Web UI | `apps/web` | Next.js screens: Board, Team, Requirements, Code, Tests, Releases, Changes. |
| API | `apps/api` | FastAPI. Validates requests, checks roles, creates projects, queues jobs. |
| Database | `services/core` | SQLite by default (`var/coworker.db`). Holds projects, tickets, artefacts, events and the job queue. |
| Worker | `services/orchestrator` | Takes one queued job at a time, runs its stage, queues the next. |
| Agents | `agents/` | One small class per role. Each has a prompt and returns a validated result. |
| Model gateway | `services/model-gateway` | The only place that talks to a model. Records every call. |
| Sandbox | `services/execution-manager` | Runs builds, tests and scans in a clean local process with limits. No Docker. |
| Git | `integrations/git` | Every project has its own repository; each task is a commit. |

## One build, step by step

1. **Start.** `POST /api/builds` creates the project and queues `team_formation`.
2. **Team.** The Delivery Lead chooses personas and writes the kickoff tickets (the Board). On the Live page the **Your AI team** panel
   shows each persona joining one by one (the feed says "Anika Rao joined the team as Delivery Lead"), then what each one is working on.
3. **Discovery** → **Requirements** → **Architecture** → **Plan.** Each stage asks an agent for a structured answer, then
   `validators.py` checks it (every story has acceptance criteria, every must-have requirement is allocated to a component, every
   task traces to a story, and so on). A failed check means the agent is asked again with the findings.
4. **Gates.** After requirements, architecture, plan, code and release there is an approval. *Autonomous* projects approve
   automatically when the checks pass. *Supervised* projects wait for a person (`approval_matrix.py` says which role).
5. **Build.** For each planned task an engineer agent works in a tool loop: list files, write files, run a build check, finish.
   Each task becomes a git commit and its ticket moves along the Board.
6. **Test.** The sandbox builds the app, runs the acceptance tests, ruff, bandit, secret and dependency scans. Then the
   **end-to-end verification** starts the app and checks it like a user (see below). If anything fails, the problem goes back to an
   engineer and everything runs again (see *The rework loop*).
7. **Document and release.** README, user guide and runbook are written, the release is packaged, and the preview keeps the app
   running so you can open it.

## End-to-end verification

Implemented in `stages/verification.py`. Two layers:

* **Platform checks** (plain code): the backend answers `/api/health`, the page has an app root, every script and stylesheet loads.
* **Verifier agent**: reads the code, then walks through each user story over HTTP, including the negative cases, and reports every
  journey with evidence. Fewer than four journeys, or any failed one, blocks the release.

## The rework loop

Implemented in `run_qa` (`stages/delivery.py`). The build is not released until it works as the user asked:

1. Run the build, acceptance tests, ruff, bandit and scans. If they pass, start the app and run the end-to-end verification.
2. If anything fails, an engineer gets the evidence (failing tests, messages, failed journeys) **plus a list of what earlier rounds
   already tried**, fixes the code, and the commit is recorded against the defect.
3. If the same tests keep failing after a code fix, QA is asked whether the *tests* are wrong.
4. Repeat from step 1. If the same problems survive `rework_stall_limit` rounds (default 3) the loop changes its prompt first and then
   stops, so it never spins on one fix. It also stops after `max_rework_rounds` (default 6).
5. When it stops without success the project is **Blocked** with the unresolved defects and failing journeys, and nothing is released.

Both limits are settings (`COWORKER_MAX_REWORK_ROUNDS`, `COWORKER_REWORK_STALL_LIMIT`); raise them for harder builds.

## The project assistant (chat)

The **Ask the assistant** button on every project page opens a chat (`assistant.py`, `routers/chat.py`, `ChatAssistant.tsx`).

1. A person describes a problem or asks a question in plain words.
2. The assistant looks at the real thing: it reads the released code (`list_files`, `read_file`) and uses the running app
   (`start_app`, `call_app`) to reproduce the problem. Each action shows as a small step in the chat. It asks one question if
   the report is too vague.
3. When it knows what is wrong it calls `open_change`, which creates a normal **change ticket** (needs the product owner or
   contributor role). The chat shows the ticket with its live status.
4. From there the usual pipeline runs: impact analysis, the engineers' fix, the rework loop (tests and end-to-end checks again
   until they pass), a new tagged version. The chat never edits code itself.

It runs outside the job queue, so you can talk while a build is running (a change can only be opened once the project is
released and idle). It always uses the live model, also for the three samples.

## Team memory: learning from experience

Implemented in `memory.py` (orchestrator) and the `lessons` table. The team does not retrain a model; it **remembers what worked**:

1. **Learn.** When a rework round fixes a problem (the symptom is gone in the next test round), the symptom, the fix and the
   earlier attempts that failed are saved as a *lesson*. Build-time fixes are saved the same way.
2. **Recall.** Before an engineer fixes something, the most similar lessons are looked up (word overlap) and shown in the prompt,
   including what did *not* work. Lessons that were shown and then led to a fix count as *helped*.
3. **Curate.** The Team tab lists lessons with a trend of rework rounds per build. A person can **pin** a lesson (always offered
   first), **disable** a wrong one, and an admin can delete it. Lessons are shared across projects.

Replayed samples never need rework, so lessons come from live builds of your own use cases.

## Pre-built accelerator for the three samples

The three example use cases (equipment loans, customer complaints, meeting rooms) have a hand-written, fully working application
in `demo-library/<sample>/app`. So the demo is predictable, a recorded **scenario** of each build is replayed:

* `accelerator.find_sample` recognises the use case by comparing its words with the recorded text.
* The project is marked in `planning_notes["accelerator"]` and the header shows **PRE-BUILT ACCELERATOR**.
* While a job for that project runs, `coworker_model_gateway/providers/recorded.py` answers model calls from
  `demo-library/<sample>/scenario/` instead of the live model, pausing between answers so the build unfolds at human pace.
  `COWORKER_DEMO_PACE=0` makes it instant; `2` makes it twice as slow.
* Everything after the model call is real: scaffolding, git, builds, pytest, ruff, bandit, the end-to-end checks and the preview. The
  recorded verifier sends real HTTP requests and decides pass or fail from the real responses.
* Any other use case, and any later change request, is built live by the configured model.

To regenerate the scenarios after editing a sample app: `python demo-library/builder.py`.

## Changes and bug fixes

After a release you open a change ticket (feature, bug fix or code improvement). The Change Analyst finds what is affected, a new
increment is built on its own branch, all earlier tests run again, and a new version is tagged with a diff against the previous one.

## Download

The Download button is enabled only when the release is approved, all tests and gates pass, no defect is open and the end-to-end
verification passed (`reporting.download_readiness`).

## Running it

```
make toolchain      # once: pinned Python and Node dependencies for the sandbox
make api            # http://localhost:8000
make worker         # picks up queued jobs
make web            # http://localhost:3000
```

Set `COWORKER_OPENAI_API_KEY` in `.env` for builds of your own use cases. The three samples need no key.
