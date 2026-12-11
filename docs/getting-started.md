# Getting started

The co-worker takes a business use case in plain language and builds a
working, tested FastAPI + React application from it - live - using an OpenAI
model for the requirements, design, code, tests and documentation.

## Prerequisites

| Tool | Version | Check |
|---|---|---|
| Python | 3.11 or newer (3.15 works; the sandbox fetches its own 3.11 via `uv`) | `python --version` |
| Node.js + npm | 20 or newer | `node --version` |
| git | 2.x | `git --version` |
| An OpenAI API key | Only for use cases of your own. The three sample use cases build without a key. | |

No Docker, `make` or `uv` is needed. Everything runs locally and uses about 1 GB of disk after setup.

## Setup (once)

Open a terminal in the project folder. Commands for Windows (PowerShell) are first, macOS and Linux second where they differ.

**1. Get the code and create a Python environment**

```powershell
git clone <repository-url> coworker
cd coworker
python -m venv .venv
.venv\Scripts\activate
```
macOS / Linux: `source .venv/bin/activate` instead of the last line.

**2. Install the Python packages** (the file `requirements.txt` lists them)

```bash
pip install -r requirements.txt
```

**3. Install the website packages**

```bash
cd apps/web
npm install
cd ../..
```

**4. Create the settings files**

```powershell
copy .env.example .env
copy apps\web\.env.example apps\web\.env.local
python -c "import secrets; print(secrets.token_urlsafe(48))"
```
macOS / Linux: use `cp` instead of `copy` and `/` in the paths.

Open `.env` and paste the long text printed by the last command right after `COWORKER_JWT_SECRET=` (the app will not start without it).
Optional: add `COWORKER_OPENAI_API_KEY=sk-...` on its own line to build use cases of your own. Never commit `.env`.

**5. Install the sandbox the AI uses to build and test apps** (needs internet, takes a few minutes)

```bash
python -m coworker_execution.toolchain
```

Skipping this step is the usual reason a build stops after Discovery: the Development stage cannot compile or test the
generated app without it. The worker also tries to install it on first start, and the home page shows a red notice
("Builds cannot run yet: ...") and refuses new builds until it is ready. Requirements: Node.js 20+ on PATH and internet access.
On Windows the build steps use a POSIX `sh`, so start the worker from **Git Bash** or **WSL** (or add Git's `usr\bin` folder to PATH).

**6. Database**

Nothing to do: the API and the worker create the local SQLite database and its tables the first time they start.
(`alembic -c apps/api/alembic.ini upgrade head` does the same by hand and is only needed for PostgreSQL.)

## Run (every time)

Use three terminals. In each one go to the project folder; in the first two also activate the environment (`.venv\Scripts\activate`
or `source .venv/bin/activate`).

| Terminal | Command | What it is |
|---|---|---|
| 1 | `uvicorn coworker_api.main:create_app --factory --port 8000` | backend, API docs at http://localhost:8000/docs |
| 2 | `python -m coworker_orchestrator.worker` | runs the builds |
| 3 | `cd apps/web` then `npm run dev` | website at http://localhost:3000 |

Open http://localhost:3000 and sign in with `demo@ey.com` / `demo`. Stop each part with Ctrl+C.

If `make` and `uv` are installed you can use the shortcuts instead: `make setup env toolchain migrate`, then `make api`,
`make worker`, `make web`.

### If something goes wrong

| Symptom | Fix |
|---|---|
| `No module named coworker_api` (or another `coworker_...`) | The environment is not active, or step 2 did not finish. Activate `.venv` and run `pip install -r requirements.txt` again. |
| `COWORKER_JWT_SECRET` or "settings" error when starting | The secret in `.env` is missing or shorter than 32 characters (step 4). |
| `npm error EACCES ... _cacache` | The global npm cache has wrong permissions. Run `npm install --cache ~/.npm-coworker`. |
| Port 3000 or 8000 already in use | Stop the other program, or start the website on another port: `npm run dev -- -p 3001`, and add `http://localhost:3001` to `COWORKER_CORS_ORIGINS` in `.env`. |
| A build says the AI service is not set up | Add `COWORKER_OPENAI_API_KEY` to `.env`, then restart terminals 1 and 2. Sample use cases do not need it. |
| `no such table: users` (or another missing table) | Update to the latest code (`git pull`) and restart terminals 1 and 2: they now create the tables themselves. On older code run `alembic -c apps/api/alembic.ini upgrade head` from the project folder, with the same `.env` as the API. |
| A build never starts | Terminal 2 (the worker) is not running. |
| Step 5 fails | It needs internet access to download packages. Behind a proxy, set `HTTPS_PROXY` first. |
| Start again from scratch | Delete the `var` folder, then repeat step 5 and start the API again. |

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
