# Getting started

The co-worker takes a business use case in plain language and builds a
working, tested FastAPI + React application from it - live - using an OpenAI
model for the requirements, design, code, tests and documentation.

## Prerequisites

| Tool | Version | Check |
|---|---|---|
| Python | 3.11 or newer | `python3 --version` |
| [uv](https://docs.astral.sh/uv/) (Python package manager) | any recent | `uv --version` (install: `pip install uv`) |
| Node.js + npm | 22 / 10 or newer | `node --version` |
| git | 2.x | `git --version` |
| make | any (macOS and Linux have it) | `make --version` |
| An OpenAI API key | Needed only for use cases of your own. The three sample use cases build without a key. | |

No Docker is needed. Everything runs locally and uses about 1 GB of disk after setup.

## First run

```bash
git clone https://github.com/shobhitag11/coworker.git     # private repo: sign in to GitHub when asked
cd coworker

make setup       # Python and web dependencies (uv sync + npm install)
make env         # creates .env with a generated secret, and apps/web/.env.local
make toolchain   # the sandbox the AI uses to build and test generated apps
make migrate     # creates the SQLite database (var/coworker.db)
```

Optional: add your key to `.env` (never commit it). Without it the three sample use cases still work.

```bash
COWORKER_OPENAI_API_KEY=sk-...
```

Then start three things, each in its own terminal, from the `coworker` folder:

```bash
make api         # backend  - http://localhost:8000  (API docs at /docs)
make worker      # runs the builds
make web         # website  - http://localhost:3000
```

Open http://localhost:3000 and sign in with `demo@ey.com` / `demo`. To stop, press Ctrl+C in each terminal.

### Windows

`make` is not installed on Windows by default. Use WSL (Ubuntu) and follow the steps above, or run the same commands in
PowerShell from the `coworker` folder:

```powershell
uv sync; cd apps/web; npm install; cd ../..
copy .env.example .env; copy apps\web\.env.example apps\web\.env.local   # then put any long random text after COWORKER_JWT_SECRET= in .env
uv run python -m coworker_execution.toolchain
uv run alembic -c apps/api/alembic.ini upgrade head
# three terminals:
uv run uvicorn coworker_api.main:create_app --factory --port 8000
uv run python -m coworker_orchestrator.worker
cd apps/web; npm run dev
```

### If something goes wrong

| Symptom | Fix |
|---|---|
| `npm error EACCES ... _cacache` | The global npm cache has wrong permissions. Run `make setup NPM_CACHE=$HOME/.npm-coworker`, or fix it with `sudo chown -R $(id -u):$(id -g) ~/.npm`. |
| Port 3000 or 8000 already in use | Stop the other program, or start the web app on another port: `cd apps/web && npm run dev -- -p 3001`, and add `http://localhost:3001` to `COWORKER_CORS_ORIGINS` in `.env`. |
| A build says the AI service is not set up | Add `COWORKER_OPENAI_API_KEY` to `.env`, then restart `make api` and `make worker`. Sample use cases do not need it. |
| A build never starts | The worker is not running. Start `make worker`. |
| `make toolchain` fails | It needs internet access to download Python and npm packages. Behind a proxy, set `HTTPS_PROXY` first. |
| Start again from scratch | `make clean` deletes all local data in `var/` (projects, repositories, database). Then run `make toolchain` and `make migrate` again. |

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
`SANDBOX_TIMEOUT_SECONDS`,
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
