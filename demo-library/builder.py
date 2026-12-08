"""Generate a recorded scenario for the platform from a compact sample spec.

``python demo-library/builder.py`` writes, for every sample under ``demo-library/<slug>/``::

    scenario/manifest.yaml
    scenario/responses/<template>.json      structured agent outputs (brief, requirements, architecture, plan, ...)
    scenario/files/TASK-nnn/...             the source each engineering task writes (copied from ``app/``)
    scenario/files/QA/...                   acceptance tests (copied from ``app/backend/tests/acceptance``)
    scenario/files/DOCS/...                 generated documentation

The platform replays this scenario through its real pipeline (see ``DemoProvider``), so tickets, gates, builds,
tests and verification are genuinely executed; only the model calls are recorded instead of live.
"""

from __future__ import annotations

import ast
import importlib
import json
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLES = ["equipment_loan_tracker", "customer_complaints", "meeting_room_booking"]

TECH_CHOICES = [
    ("language", "python-3.11", "Runtime of the approved sandbox.", None),
    ("backend-framework", "fastapi", "JSON API and static hosting of the UI in one service.", "ADR-001"),
    ("language-frontend", "typescript", "Typed frontend code.", "ADR-001"),
    ("frontend", "react", "Single-page UI served by the backend.", "ADR-001"),
    ("frontend-build", "vite", "Frontend build in the sandbox.", "ADR-001"),
    ("data-access", "sqlalchemy-2", "ORM; portable between SQLite and PostgreSQL.", "ADR-002"),
    ("database-development", "sqlite", "Isolated database per test and per preview.", "ADR-002"),
    ("database-production", "postgresql", "Target database for shared environments.", "ADR-002"),
    ("validation", "pydantic-2", "Request and response validation.", None),
    ("testing", "pytest", "Acceptance tests through the FastAPI TestClient.", None),
    ("static-analysis", "ruff", "Lint gate.", None),
    ("security-analysis", "bandit", "SAST gate.", None),
    ("packaging", "local-launcher", "One-click launcher scripts.", None),
    ("identity", "header-demo-identity", "Federation is out of scope for this application.", "ADR-003"),
]


def ref(kind: str, value: str) -> dict:
    return {"kind": kind, "ref": value}


def num(prefix: str, n: int, width: int = 3) -> str:
    return f"{prefix}-{n:0{width}d}"


class Scenario:
    def __init__(self, spec: dict, app_dir: Path) -> None:
        self.s = spec
        self.app = app_dir
        self.stories = spec["stories"]
        self.functional = [r for r in spec["requirements"] if r["type"] == "functional"]
        self.nfrs = [r for r in spec["requirements"] if r["type"] == "non_functional"]
        self.keys: dict[int, str] = {}
        f = n = 0
        for index, r in enumerate(spec["requirements"]):
            if r["type"] == "functional":
                f += 1
                self.keys[index] = num("REQ", f)
            else:
                n += 1
                self.keys[index] = num("NFR", n)

    # -------------------------------------------------------------- helpers

    def rk(self, *names: str) -> list[str]:
        """Requirement keys for requirement ids given as the spec's short ``id`` values."""
        by_id = {r["id"]: self.keys[i] for i, r in enumerate(self.s["requirements"])}
        return [by_id[n] for n in names]

    def sk(self, number: int) -> str:
        return num("US", number)

    def ack(self, story: int, index: int) -> str:
        return f"AC-{story:03d}-{index}"

    # -------------------------------------------------------------- discovery & requirements

    def discovery(self) -> dict:
        s = self.s
        objectives = [{"id": f"OBJ-{i}", "statement": t} for i, t in enumerate(s["objectives"], start=1)]
        brief = {
            "key": "BRIEF-001", "title": s["title"], "problem_statement": s["problem"],
            "business_objectives": objectives,
            "users": [{"role": r, "description": d} for r, d in s["users"]],
            "in_scope": s["in_scope"], "out_of_scope": s["out_of_scope"], "constraints": s["constraints"],
            "systems": ["No external systems; the application is self-contained with synthetic demo data."],
            "success_measures": s["success_measures"],
            "assumptions": [{"id": f"ASM-{i}", "statement": t, "source_refs": [ref("project", "problem_statement")]}
                            for i, t in enumerate(s["assumptions"], start=1)],
            "open_issues": [],
            "source_refs": [ref("project", "problem_statement")],
        }
        return {"brief": brief, "questions": []}

    def requirements(self) -> dict:
        s = self.s
        reqs = []
        for index, r in enumerate(s["requirements"]):
            reqs.append({
                "key": self.keys[index], "title": r["title"], "description": r["description"], "type": r["type"],
                "priority": r["priority"], "objective_refs": [f"OBJ-{o}" for o in r.get("objectives", [])],
                "source_refs": [ref("brief", "OBJ-1")] if r["type"] == "functional" else [ref("brief", "ASM-1")],
            })
        epics = [{"key": "EPIC-001", "title": s["title"], "description": s["problem"],
                  "requirement_refs": [r["key"] for r in reqs]}]
        features, stories, criteria = [], [], []
        for fi, feature in enumerate(s["features"], start=1):
            feature_reqs = sorted({k for n in feature["stories"] for k in self.rk(*self.stories[n - 1]["reqs"])})
            features.append({"key": num("FEAT", fi), "title": feature["title"], "epic_ref": "EPIC-001",
                             "description": feature["description"], "requirement_refs": feature_reqs})
        story_feature = {n: num("FEAT", fi) for fi, f in enumerate(s["features"], start=1) for n in f["stories"]}
        for n, st in enumerate(self.stories, start=1):
            stories.append({
                "key": self.sk(n), "title": st["title"], "as_a": st["as_a"], "i_want": st["i_want"],
                "so_that": st["so_that"], "feature_ref": story_feature[n],
                "requirement_refs": self.rk(*st["reqs"]), "priority": st["priority"],
            })
            for i, text in enumerate(st["criteria"], start=1):
                criteria.append({"key": self.ack(n, i), "story_ref": self.sk(n), "statement": text})
        return {"requirements": reqs, "epics": epics, "features": features, "stories": stories,
                "acceptance_criteria": criteria}

    # -------------------------------------------------------------- architecture

    def architecture(self) -> dict:
        s = self.s
        all_reqs = [self.keys[i] for i in range(len(s["requirements"]))]
        decisions = [
            {"key": "ADR-001", "title": "One FastAPI service hosting a React single-page UI", "status": "proposed",
             "context": "The application needs a JSON API and an interactive UI, run as one local process.",
             "decision": "FastAPI serves the API under /api and the built React app at /.",
             "consequences": "One process to run, test and preview; the UI is a static build.",
             "alternatives": ["Separate API and UI services", "Server-rendered pages"],
             "requirement_refs": self.rk(*s["adr1_reqs"])},
            {"key": "ADR-002", "title": "SQLAlchemy 2 over SQLite for the demo database", "status": "proposed",
             "context": "Data must persist between restarts without extra infrastructure.",
             "decision": "Use SQLAlchemy models; SQLite for development, PostgreSQL via DATABASE_URL elsewhere.",
             "consequences": "Zero-setup local runs; the schema is portable.", "alternatives": ["Raw SQL", "In-memory"],
             "requirement_refs": self.rk(*s["adr2_reqs"])},
            {"key": "ADR-003", "title": "Development-only identity through a request header", "status": "proposed",
             "context": "The application distinguishes roles, but enterprise identity is out of scope.",
             "decision": "The signed-in person is sent as X-User-Id; the server looks up the role on every request.",
             "consequences": "Easy to demonstrate roles; must be replaced by the approved identity provider before "
                             "any shared deployment.", "alternatives": ["SSO integration"],
             "requirement_refs": self.rk(*s["authz"])},
            {"key": "ADR-004", "title": "Business rules enforced on the server", "status": "proposed",
             "context": "Rules such as " + s["rules_summary"] + " must hold regardless of the client used.",
             "decision": "Every rule is checked in the API layer and covered by acceptance tests; the UI only "
                         "reflects the server's answers.",
             "consequences": "The rules cannot be bypassed from the browser.", "alternatives": ["Client-side checks"],
             "requirement_refs": self.rk(*s["rules_reqs"])},
        ]
        components = []
        for ci, c in enumerate(s["components"], start=1):
            components.append({"key": num("COMP", ci), "name": c["name"], "responsibility": c["responsibility"],
                               "technology": c["technology"], "interfaces": c["interfaces"],
                               "requirement_refs": self.rk(*c["reqs"])})
        entities = [{"name": e["name"], "description": e["description"],
                     "fields": [{"name": n, "type": t, "required": r, "description": d}
                                for n, t, r, d in e["fields"]], "relationships": e.get("relationships", [])}
                    for e in s["entities"]]
        endpoints = [{"method": m, "path": p, "summary": summary, "request_body": body, "response": resp,
                      "roles": roles, "story_refs": [self.sk(n) for n in story_numbers]}
                     for m, p, summary, body, resp, roles, story_numbers in s["endpoints"]]
        story_keys = [self.sk(n) for n in range(1, len(self.stories) + 1)]
        return {
            "architecture": {
                "key": "ARCH-001", "title": s["title"], "overview": s["architecture_overview"],
                "context": s["architecture_context"],
                "technology_choices": [
                    {"area": a, "catalogue_id": c, "rationale": r, **({"adr_ref": adr} if adr else {})}
                    for a, c, r, adr in TECH_CHOICES],
                "security_design": s["security_design"], "deployment_view": (
                    "One local process started by the one-click launcher; the SQLite file lives beside the app. "
                    "Shared environments set DATABASE_URL to PostgreSQL."),
                "diagram_mermaid": s["diagram"], "requirement_refs": all_reqs,
            },
            "components": components,
            "data_model": {"key": "DM-001", "entities": entities, "requirement_refs": self.rk(*s["data_reqs"])},
            "api_specification": {"key": "API-001", "base_path": "/", "endpoints": endpoints},
            "workflow": {"key": "WF-001", "name": s["workflow"]["name"], "states": s["workflow"]["states"],
                         "initial_state": s["workflow"]["states"][0],
                         "transitions": [{"from_state": a, "to_state": b, "trigger": t, "roles": r}
                                         for a, b, t, r in s["workflow"]["transitions"]],
                         "story_refs": story_keys},
            "decisions": decisions,
        }

    # -------------------------------------------------------------- plan

    def plan(self) -> dict:
        s = self.s
        all_stories = [self.sk(n) for n in range(1, len(self.stories) + 1)]
        all_acs = [self.ack(n, i) for n, st in enumerate(self.stories, start=1)
                   for i in range(1, len(st["criteria"]) + 1)]
        milestone = "Complete working application"
        tasks = [{
            "key": "TASK-001", "title": "Scaffold the service",
            "description": "Create the repository from the approved fullstack-fastapi-react template.",
            "kind": "scaffold", "story_refs": [], "acceptance_criterion_refs": [], "technical_refs": ["ADR-001"],
            "depends_on": [], "estimate_points": 1, "priority": "must", "milestone": milestone,
            "milestone_order": 1, "scaffold_template": "fullstack-fastapi-react", "assignee_ref": "AGT-004"}]
        for index, t in enumerate(s["tasks"], start=2):
            tasks.append({
                "key": num("TASK", index), "title": t["title"], "description": t["description"],
                "kind": "implementation", "story_refs": all_stories if t["stories"] == "all" else
                [self.sk(n) for n in t["stories"]],
                "acceptance_criterion_refs": all_acs if t["stories"] == "all" else
                [self.ack(n, i) for n in t["stories"] for i in range(1, len(self.stories[n - 1]["criteria"]) + 1)],
                "technical_refs": t["technical"], "depends_on": [num("TASK", d) for d in t["depends"]],
                "estimate_points": t["points"], "priority": "must", "milestone": milestone, "milestone_order": 1,
                "assignee_ref": t["assignee"]})
        return {"tasks": tasks, "stories_without_tasks": []}

    # -------------------------------------------------------------- engineering, QA, docs

    def engineering(self) -> dict[str, dict]:
        out = {}
        for index, t in enumerate(self.s["tasks"], start=2):
            key = num("TASK", index)
            out[key] = {"summary": t["summary"],
                        "changes": [{"path": p, "action": "create", "content": {"$file": f"{key}/{p}"}}
                                    for p in t["files"]]}
        return out

    def qa(self) -> dict:
        tests_dir = self.app / "backend" / "tests" / "acceptance"
        files, cases = [], []
        for path in sorted(tests_dir.glob("*.py")):
            files.append({"path": f"backend/tests/acceptance/{path.name}", "action": "create",
                          "content": {"$file": f"QA/tests/acceptance/{path.name}"}})
        found = {}
        for path in sorted(tests_dir.glob("test_*.py")):
            for node in ast.parse(path.read_text()).body:
                if isinstance(node, ast.FunctionDef) and node.name.startswith("test_"):
                    found[node.name] = path.name
        mapping = self.s["tests"]
        missing = set(mapping) - set(found)
        assert not missing, f"tests named in the spec but absent: {missing}"
        covered: set[str] = set()
        for index, (fn, acs) in enumerate(mapping.items(), start=1):
            ac_keys = [self.ack(n, i) for n, i in acs]
            covered.update(ac_keys)
            cases.append({
                "key": num("TC", index), "title": fn.removeprefix("test_").replace("_", " ").capitalize(),
                "level": "api", "story_refs": sorted({self.sk(n) for n, _ in acs}),
                "acceptance_criterion_refs": ac_keys, "test_file": f"tests/acceptance/{found[fn]}",
                "test_function": fn})
        every = {self.ack(n, i) for n, st in enumerate(self.stories, start=1)
                 for i in range(1, len(st["criteria"]) + 1)}
        assert every <= covered, f"acceptance criteria without a test: {sorted(every - covered)}"
        return {
            "test_plan": {
                "key": "TP-001", "scope": "Every user story of the application",
                "strategy": "Acceptance tests drive the real API through the FastAPI TestClient against an isolated "
                            "SQLite database, one scenario per acceptance criterion group.",
                "test_levels": ["api"],
                "entry_criteria": ["Build gate passed in the sandbox."],
                "exit_criteria": ["All test cases pass.", "Every acceptance criterion is covered."],
                "story_refs": [self.sk(n) for n in range(1, len(self.stories) + 1)]},
            "test_cases": cases, "files": files}

    def review(self) -> dict:
        return {"verdict": "approve_with_recommendations",
                "summary": f"The {self.s['title'].lower()} meets its requirements; a few hardening items remain "
                           f"for a shared deployment.",
                "comments": [
                    {"severity": "praise", "text": "Business rules are enforced on the server and covered by tests."},
                    {"severity": "minor", "text": "Replace the header-based demo identity before any shared use."}],
                "recommendations": ["Add pagination to list endpoints before data volumes grow.",
                                    "Move the demo identity to the approved identity provider."]}

    def docs(self) -> tuple[dict, dict[str, str]]:
        s = self.s
        roles = "\n".join(f"- **{r}** - {d}" for r, d in s["users"])
        stories = "\n".join(f"- {st['title']}" for st in self.stories)
        readme = (f"# {s['title']}\n\n{s['problem']}\n\n## What it does\n\n{stories}\n\n## Roles\n\n{roles}\n\n"
                  "## Run it\n\nUse the one-click launcher in the release package, or:\n\n```\ncd backend\n"
                  "pip install -r requirements.txt\ncd ../frontend && npm install && npm run build\ncd ../backend\n"
                  "uvicorn app.main:create_app --factory --port 8000\n```\n\nThe application seeds demo data on first "
                  "start. Choose who you are signed in as from the selector at the top right.\n")
        guide = (f"# User guide\n\nUse the **Signed in as** selector at the top right to switch between people.\n\n"
                 f"## Roles\n\n{roles}\n\n## Tasks\n\n" + "\n".join(f"### {st['title']}\n\n"
                 f"As {st['as_a']}, {st['i_want']} so that {st['so_that']}.\n" for st in self.stories))
        runbook = (f"# Runbook - {s['title']}\n\n## Start\n\nRun the launcher script (`launch.sh` / `launch.bat`) or "
                   "`uvicorn app.main:create_app --factory --port 8000` from `backend/`.\n\n## Health\n\n"
                   "`GET /api/health` returns `{\"status\": \"ok\"}`.\n\n## Data\n\nThe SQLite file named by "
                   "`DATABASE_URL` (default `./app.db`) holds all data. Delete it to reset to the demo data.\n\n"
                   "## Troubleshooting\n\n| Symptom | Action |\n| --- | --- |\n| Blank page | Rebuild the frontend "
                   "(`npm run build`) so `frontend/dist` exists. |\n| 401 from the API | Choose a person in the "
                   "Signed in as selector. |\n| Port in use | Start uvicorn with another `--port`. |\n")
        files = {"README.md": readme, "user-guide.md": guide, "runbook.md": runbook}
        response = {"readme_md": {"$file": "DOCS/README.md"}, "user_guide_md": {"$file": "DOCS/user-guide.md"},
                    "runbook_md": {"$file": "DOCS/runbook.md"}, "known_limitations": s["limitations"]}
        return response, files

    # -------------------------------------------------------------- team

    def team(self) -> dict:
        s = self.s
        agents = [{"key": f"AGT-{i:03d}", "name": a["name"], "role": a["role"], "capability": a["capability"],
                   "persona": a["persona"], "responsibilities": a["responsibilities"], "skills": a["skills"]}
                  for i, a in enumerate(s["agents"], start=1)]
        title = s["title"].lower()
        t = [
            ("K1", "discovery", "story", f"Confirm scope, roles and assumptions for the {title}",
             "Capture who uses the application, what is in and out of scope, and the assumptions made.",
             "Read the brief, list the user roles and record explicit assumptions.",
             ["Use-case brief with objectives and users", "Assumptions have sources"], "AGT-002", "high", []),
            ("K2", "requirements", "story", "Write requirements, stories and acceptance criteria",
             "Turn the brief into traceable requirements, user stories and testable acceptance criteria.",
             "Derive requirements from objectives; give every story acceptance criteria.",
             ["Requirements traced to objectives", "Every story has acceptance criteria"], "AGT-002", "high", ["K1"]),
            ("K3", "requirements", "task", f"Review {s['specialist_focus']} rules",
             f"Check that the {s['specialist_focus']} rules in the requirements are complete and unambiguous.",
             "Compare each rule with its acceptance criteria and note gaps.",
             ["Rules reviewed", "Gaps recorded"], "AGT-007", "medium", ["K2"]),
            ("K4", "design", "story", "Design the architecture, data model and API",
             "Choose approved technology, define components, data model, API and workflow.",
             "Allocate every must requirement to a component and record decisions as ADRs.",
             ["Architecture package approved", "Every must requirement allocated"], "AGT-003", "high", ["K2"]),
            ("K5", "design", "task", f"Review data model for {s['specialist_focus']}",
             "Check the entities and fields support the rules and reporting the application needs.",
             "Walk each story through the data model.", ["Data model reviewed"], "AGT-007", "medium", ["K4"]),
            ("K6", "planning", "story", "Plan the delivery",
             "Break the design into traceable implementation tasks and order them.",
             "One scaffold task, then foundation, rules, UI shell and screens.",
             ["Every story has a task", "Dependencies acyclic"], "AGT-001", "high", ["K4"]),
            ("K7", "build", "story", "Build the backend", "Implement models, seed data, API and business rules.",
             "Models and seed first, then endpoints and rule checks.",
             ["Backend builds", "Rules enforced on the server"], "AGT-004", "high", ["K6"]),
            ("K8", "build", "story", "Build the web UI", "Implement the React screens for every role.",
             "Shared client and styles first, then each screen.",
             ["Frontend builds", "Every story reachable in the UI"], "AGT-005", "high", ["K6"]),
            ("K9", "build", "task", f"Check {s['specialist_focus']} behaviour in the build",
             "Spot-check the implemented behaviour against the rules.", "Exercise the main journeys.",
             ["Behaviour matches the rules"], "AGT-007", "medium", ["K7"]),
            ("K10", "testing", "story", "Verify acceptance criteria and run the application end to end",
             "Run the acceptance tests and the end-to-end verification against the running application.",
             "Tests first, then drive every journey through the running app.",
             ["All acceptance tests pass", "End-to-end verification passes"], "AGT-006", "high", ["K7", "K8"]),
            ("K11", "release", "task", "Prepare and sign off the release",
             "Assemble the release package, documentation and runbook.", "Confirm gates, then package.",
             ["Release package built", "Runbook present"], "AGT-001", "high", ["K10"]),
        ]
        tickets = [{"ref": r, "phase": ph, "type": ty, "title": ti, "description": de, "approach": ap,
                    "definition_of_done": dod, "assignee": ag, "priority": pr, "depends_on": dep}
                   for r, ph, ty, ti, de, ap, dod, ag, pr, dep in t]
        return {"rationale": s["team_rationale"], "agents": agents, "tickets": tickets}

    # -------------------------------------------------------------- write

    def write(self, out: Path) -> None:
        if out.exists():
            shutil.rmtree(out)
        responses = out / "responses"
        files = out / "files"
        responses.mkdir(parents=True)
        files.mkdir(parents=True)

        def dump(name: str, payload: dict) -> None:
            (responses / f"{name}.json").write_text(json.dumps(payload, indent=1) + "\n")

        discovery = self.discovery()
        for name in ("discovery.autonomous", "discovery.initial", "discovery.refine"):
            dump(name, discovery)
        dump("business_analyst.generate", self.requirements())
        dump("solution_architect.generate", self.architecture())
        dump("planner.generate", self.plan())
        dump("delivery_lead.form_team", self.team())
        dump("qa.generate", self.qa())
        dump("reviewer.review", self.review())
        docs_response, docs_files = self.docs()
        dump("documentation.generate", docs_response)
        for key, payload in self.engineering().items():
            dump(f"engineering.implement_task__{key}", payload)
            for change in payload["changes"]:
                src = self.app / change["path"]
                dest = files / key / change["path"]
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(src.read_text())
        for path in (self.app / "backend" / "tests" / "acceptance").glob("*.py"):
            dest = files / "QA" / "tests" / "acceptance" / path.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(path.read_text())
        for name, text in docs_files.items():
            dest = files / "DOCS" / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text)
        (out.parent / "use_case.txt").write_text(self.s["use_case"] + "\n")
        (out / "journeys.json").write_text(json.dumps(self.s["journeys"], indent=1) + "\n")
        (out / "manifest.yaml").write_text(
            f"name: {self.s['slug']}\nversion: \"1.0.0\"\ndescription: >\n  Recorded build of the {self.s['title']}, "
            f"replayed by the demo accelerator.\n")


def main() -> None:
    sys.path.insert(0, str(HERE))
    for module_name in SAMPLES:
        spec = importlib.import_module(f"specs.{module_name}").SPEC
        app_dir = HERE / spec["slug"] / "app"
        Scenario(spec, app_dir).write(HERE / spec["slug"] / "scenario")
        print(f"wrote scenario for {spec['slug']}")


if __name__ == "__main__":
    main()
