"""QA stage: bounded fix/retest loop and blocking quality gates (README 8, Phase 4)."""

from __future__ import annotations

import pytest

from ..conftest import SCENARIO
from ..fakes import FakeSandbox


@pytest.fixture()
def sandbox(request):
    # The default of 2 failing runs covers the QA probe run and the first gate run.
    return FakeSandbox(failing={"test_decision_reason_is_recorded"}, fail_runs=getattr(request, "param", 2))


def test_qa_fix_loop_creates_fixes_and_verifies_defect(pilot, client, overrides):
    overrides["engineering.fix__qa-1"] = {
        "summary": "Record the reason before committing the decision.",
        "changes": [{"path": "backend/app/services/approvals.py", "action": "update",
                     "content": (SCENARIO / "files" / "TASK-005" / "app" / "services" / "approvals.py").read_text()
                     + "\n# reason persisted with the decision\n"}]}
    pilot.through_planning()
    pilot.decide("DELIVERY_PLAN", pilot.headers["tech.lead@gds.ey.com"])
    assert pilot.project()["state"] == "QA"
    defects = client.get(pilot.url("/artefacts?type=Defect"), headers=pilot.po).json()
    assert len(defects) == 1
    defect = client.get(pilot.url(f"/artefacts/{defects[0]['id']}"), headers=pilot.po).json()
    assert defect["content"]["status"] == "verified"
    assert [v["change_note"] for v in defect["versions"]][-2:] == ["status -> fixed", "status -> verified"]
    executions = client.get(pilot.url("/artefacts?type=TestExecution"), headers=pilot.po).json()
    assert len(executions) == 2
    fix = [c for c in client.get(pilot.url("/artefacts?type=SourceChange"), headers=pilot.po).json()
           if "reason" in (c["title"] or "")]
    assert fix
    pilot.decide("CODE_MERGE", pilot.headers["engineer@gds.ey.com"])
    assert pilot.project()["state"] == "RELEASE_REVIEW"


def _fix(path: str, note: str) -> dict:
    return {"summary": note, "changes": [{"path": f"backend/{path}", "action": "update",
                                          "content": (SCENARIO / "files" / "TASK-005" / path).read_text()
                                          + f"\n# {note}\n"}]}


@pytest.mark.parametrize("sandbox", [99], indirect=True)
def test_exhausted_fix_loop_blocks_release(pilot, client, overrides, services):
    services.settings.max_rework_rounds = 2
    overrides["engineering.fix__qa-1"] = _fix("app/services/approvals.py", "attempt one")
    overrides["engineering.fix__qa-2"] = _fix("app/services/approvals.py", "attempt two")
    pilot.through_planning()
    pilot.decide("DELIVERY_PLAN", pilot.headers["tech.lead@gds.ey.com"])
    project = pilot.project()
    assert project["state"] == "BLOCKED", project
    assert "unresolved defect" in project["status_reason"]
    assert set(project["available_actions"]) >= {"retry", "revise"}
    defects = client.get(pilot.url("/artefacts?type=Defect"), headers=pilot.po).json()
    statuses = {client.get(pilot.url(f"/artefacts/{d['id']}"), headers=pilot.po).json()["content"]["status"]
                for d in defects}
    assert statuses == {"unresolved"}
    executions = client.get(pilot.url("/artefacts?type=TestExecution"), headers=pilot.po).json()
    assert len(executions) == services.settings.max_rework_rounds + 1
    assert not [a for a in client.get(pilot.url("/approvals"), headers=pilot.po).json()
                if a["gate"] == "CODE_MERGE"]
