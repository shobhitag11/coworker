# Getting started

The co-worker takes a business use case in plain language and builds a
working, tested FastAPI + React application from it - live - using an OpenAI
model for the requirements, design, code, tests and documentation.

## Prerequisites

| Tool | Version used |
|---|---|
| Python + uv | 3.11 |
| Node.js / npm | 22 / 10 |
| git | 2.x |
| An OpenAI API key | with access to the model in `COWORKER_OPENAI_MODEL` (default `gpt-4.1`) |

## First run

```bash
make setup           # uv sync + npm install (NPM_CACHE=/path to use a separate npm cache)
make env             # .env with a generated COWORKER_JWT_SECRET
make toolchain        # local build/test toolchain (pinned Python venv + frontend packages); no Docker
make migrate         # creates the SQLite database var/coworker.db
```

Add your key to `.env` (never commit it):

```bash
COWORKER_OPENAI_API_KEY=sk-...
COWORKER_OPENAI_MODEL=gpt-4.1
```

Then run, in three terminals:

```bash
make api             # http://localhost:8000  (OpenAPI at /docs)
make worker          # executes builds in the local sandbox and starts previews
make web             # http://localhost:3000
```

## Who is on the project

The header strip and the **AI team** tab show the personas the Delivery Lead built for your use case (name, role,
responsibilities, work email) next to the people who approve each step. Two different groups, one roster: AI agents carry an
**AI agent** badge, people a **Person** badge. Use **Edit name and details** on an agent card (or **Edit name** on a person) to
rename them; agent emails must end in `@ey.com` or `@gds.ey.com`. The bar at the bottom of every project page shows which
tickets are being worked on right now and by whom. Navigation is the left sidebar, grouped Start, Plan, Build, Release; the
**now** pill marks the stage the project is in.

## Download, bug fixes and improvements

The **Download** buttons stay disabled until the build went smoothly: released and approved, every test passing, all quality
and security checks passing, no open defects. The reasons are listed beside the button. Earlier released versions can always be
downloaded from **Changes → Versions**.

After release, **Changes** (or the *Report a bug* / *Improve the code* buttons on Run and download, and the links on the Code
tab) lets you tell the AI team what to fix or improve. A bug report asks what happened, what you expected and the steps; the
Change Analyst names the likely root cause, the engineers fix it, QA adds a test that reproduces the bug, and the result is a new
version. **What changed** on that version shows the exact files and lines the AI changed.

## Build a use case

1. Open http://localhost:3000 and sign in with `demo@ey.com` / `demo` (the form is prefilled). That account is a member of every project with every role.
2. Describe the use case - who uses it, what they need to do, any rules - or
   pick an example, and choose **Build it**.
3. The **Live** tab streams every step: brief and assumptions, requirements,
   architecture, plan, each task as the engineer writes files and runs the
   build, acceptance tests and quality gates, documentation and release.
4. When the build is released the application starts automatically: use
   **Open app** (or the embedded preview) and **Download source (.zip)**.
   Browse the generated files on the **Code** tab.

Tick **Let me approve each step** to review requirements,
architecture, plan, code and release yourself (supervised mode).

If a build blocks (e.g. tests still failing after the bounded fix loop), use
**Retry failed step** or **Revise with feedback** in the project header.

## Tests

```bash
make test        # all tests; sandbox tests skip if the toolchain is missing
make test-fast   # without the sandbox tests
make lint
make typecheck   # web
```

Automated tests replace the model with a recorded fixture
(`tests/fixtures/scenario`) so they are deterministic and free; everything else
(git, sandbox builds, tests, gates, preview) runs for real.

## Configuration reference

Environment variables prefixed `COWORKER_` (see `.env.example` and
`services/core/coworker_core/settings.py`): `MODEL_PROVIDER` (`openai` |
`azure_openai`), `OPENAI_API_KEY`, `OPENAI_MODEL`, `OPENAI_BASE_URL`,
`AGENT_MAX_TURNS`, `BUILD_MAX_FIX_ITERATIONS`, `QA_MAX_FIX_ITERATIONS`,
`SANDBOX_IMAGE`, `SANDBOX_CPUS`, `SANDBOX_MEMORY`, `SANDBOX_TIMEOUT_SECONDS`,
`DATABASE_URL`, `JWT_SECRET`.

## Working with the team and changing a built application

* **Team** tab: the agents the Delivery Lead chose for your use case, their roles and workload.
* **Board** tab: every ticket as a Kanban board or list; open a ticket to read how the work will be done,
  its definition of done, comments and hand-offs between agents, linked commits and the change log.
  You can comment, re-assign and re-prioritise; export the board as CSV.
* **Changes** tab: after release, describe a change; it is analysed, broken into tickets, built on its own
  branch, regression-tested and released as a new version (`0.2.0`, ...). Download any version, or the handover report.
* **Run it on your computer**: the download bundle contains `run.bat` (Windows), `run.command` (macOS) and
  `run.sh` (Linux). Unzip, double-click, and the browser opens. It needs Python and Node.js; no Docker.

## Understanding the flow

See [how-it-works.md](how-it-works.md) and the diagram in [workflow.html](workflow.html). The three sample use cases build from recorded scenarios without an API key (ADR-016).
