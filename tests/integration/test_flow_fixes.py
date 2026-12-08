"""Regressions found by running real builds: stale defects, faulty tests, and re-running a stale validation."""

from __future__ import annotations

import json

import pytest

from ..conftest import SCENARIO
from ..fakes import FakeSandbox

FAILING = "test_decision_reason_is_recorded"


def _scenario(name: str) -> dict:
    return json.loads((SCENARIO / "responses" / f"{name}.json").read_text())


@pytest.fixture()
def sandbox(request):
    return FakeSandbox(failing={FAILING}, fail_runs=getattr(request, "param", 99))


@pytest.mark.parametrize("sandbox", [99], indirect=True)
def test_defects_from_a_blocked_run_are_closed_when_the_retry_passes_so_the_release_can_proceed(pilot, client, sandbox,
                                                                                                  overrides):
    pilot.through_planning()
    pilot.decide("DELIVERY_PLAN", pilot.headers["tech.lead@gds.ey.com"])
    assert pilot.project()["state"] == "BLOCKED"
    defects = client.get(pilot.url("/artefacts?type=Defect"), headers=pilot.po).json()
    statuses = {client.get(pilot.url(f"/artefacts/{d['id']}"), headers=pilot.po).json()["content"]["status"]
                for d in defects}
    assert defects and statuses == {"unresolved"}

    sandbox.fail_runs = 0  # the cause is fixed (e.g. after human guidance); retry the failed step
    assert client.post(pilot.url("/actions/retry"), headers=pilot.po).status_code == 200
    assert pilot.project()["state"] == "QA"
    after = {d["key"]: client.get(pilot.url(f"/artefacts/{d['id']}"), headers=pilot.po).json()["content"]["status"]
             for d in client.get(pilot.url("/artefacts?type=Defect"), headers=pilot.po).json()}
    assert set(after.values()) == {"verified"}, after  # stale defects no longer block anything
    bugs = [t for t in client.get(pilot.url("/tickets?type=bug"), headers=pilot.po).json()]
    assert bugs and {b["status"] for b in bugs} == {"DONE"}

    pilot.decide("CODE_MERGE", pilot.headers["engineer@gds.ey.com"])
    release = pilot.pending("RELEASE")
    assert release["validation_passed"] is True, release["validation_findings"]  # was: N x "DEF-nnn is unresolved"
    pilot.decide("RELEASE", pilot.headers["release.owner@ey.com"])
    assert pilot.project()["state"] == "RELEASE_READY"


def test_qa_repairs_its_own_tests_when_a_code_fix_does_not_change_the_failures(pilot, client, overrides, provider):
    original = provider.base._resolve(_scenario("qa.generate"))  # inline the recorded test files
    repaired = json.loads(json.dumps(original).replace(FAILING, FAILING + "_repaired"))
    overrides["qa.generate"] = [original, repaired]
    pilot.through_planning()
    pilot.decide("DELIVERY_PLAN", pilot.headers["tech.lead@gds.ey.com"])

    project = pilot.project()
    assert project["state"] == "QA", project  # QA gates passed after the repair; waiting for the merge approval
    assert len([r for r in provider.requests if r.template_id == "qa.generate"]) == 2
    events = pilot.events()
    assert any("still fail after a code fix; asking QA to check the tests" in e["message"] for e in events)
    assert sum("is fixing" in e["message"] for e in events) == 1  # one engineer attempt, then QA repaired its tests
    files = client.get(pilot.url("/files"), headers=pilot.po).json()["files"]
    assert "backend/tests/acceptance/test_approval.py" in files
    content = client.get(pilot.url("/files/content"), headers=pilot.po,
                         params={"path": "backend/tests/acceptance/test_approval.py"}).json()["content"]
    assert FAILING + "_repaired" in content
    assert pilot.pending("CODE_MERGE")["validation_passed"] is True


@pytest.mark.parametrize("sandbox", [0], indirect=True)
def test_a_pending_approval_can_be_rechecked_after_the_validation_rules_change(pilot, client, overrides, monkeypatch):
    plan = _scenario("planner.generate")
    plan["tasks"][2]["depends_on"] = ["TASK-999"]
    overrides["planner.generate"] = plan
    pilot.through_planning()
    approval = pilot.pending("DELIVERY_PLAN")
    assert approval["validation_passed"] is False
    again = client.post(pilot.url(f"/approvals/{approval['id']}/recheck"), headers=pilot.po)
    assert again.status_code == 200 and again.json()["validation_passed"] is False  # same rules, same finding

    monkeypatch.setattr("coworker_orchestrator.commands.validate_plan", lambda *a, **k: [])  # rules relaxed
    fixed = client.post(pilot.url(f"/approvals/{approval['id']}/recheck"), headers=pilot.po)
    assert fixed.json()["validation_passed"] is True and fixed.json()["validation_findings"] == []
    decided = client.post(pilot.url(f"/approvals/{approval['id']}/decision"),
                          headers=pilot.headers["tech.lead@gds.ey.com"], json={"decision": "APPROVED"})
    assert decided.status_code == 200


@pytest.mark.parametrize("sandbox", [0], indirect=True)
def test_recheck_is_limited_to_gates_validated_from_artefacts_and_to_pending_approvals(pilot, client):
    pilot.full_run()
    merge = [a for a in client.get(pilot.url("/approvals"), headers=pilot.po).json() if a["gate"] == "CODE_MERGE"][0]
    assert client.post(pilot.url(f"/approvals/{merge['id']}/recheck"), headers=pilot.po).status_code == 409  # decided
    pilot.create()  # a second project in the same state machine
    assert client.post(pilot.url("/approvals/nope/recheck"), headers=pilot.po).status_code == 404


@pytest.mark.parametrize("sandbox", [0], indirect=True)
def test_a_release_blocked_by_stale_defects_can_be_rechecked_and_released(pilot, client, services):
    from coworker_contracts.enums import ActorType
    from coworker_orchestrator import artefact_store as store

    pilot.through_planning()
    pilot.decide("DELIVERY_PLAN", pilot.headers["tech.lead@gds.ey.com"])
    assert pilot.pending("CODE_MERGE")  # QA passed
    with services.session_factory() as session:  # defects an earlier blocked run left behind (the EQUI-001 situation)
        for number in (1, 2):
            store.upsert_artefact(session, project_id=pilot.project_id, type_="Defect", created_by_type=ActorType.SYSTEM,
                                  created_by="orchestrator", owner="qa", content={
                                      "key": f"DEF-9{number:02d}", "title": "stale", "description": "from an old run",
                                      "severity": "major", "status": "unresolved", "test_execution_ref": "TE-001"})
        from sqlalchemy import select

        from coworker_core.db import Approval, Project
        from coworker_orchestrator.approval_matrix import GATES

        merge = session.scalar(select(Approval).where(Approval.project_id == pilot.project_id,
                                                      Approval.gate == "CODE_MERGE", Approval.status == "PENDING"))
        merge.snapshot = store.snapshot(session, session.get(Project, pilot.project_id).id,
                                        GATES[merge.gate].artefact_types)  # as if the defects pre-dated the request
        session.commit()
    pilot.decide("CODE_MERGE", pilot.headers["engineer@gds.ey.com"])
    release = pilot.pending("RELEASE")
    assert release["validation_passed"] is False
    assert {f["code"] for f in release["validation_findings"]} == {"OPEN_DEFECT"}

    rechecked = client.post(pilot.url(f"/approvals/{release['id']}/recheck"), headers=pilot.po)
    assert rechecked.status_code == 200, rechecked.text
    fresh = pilot.pending("RELEASE")
    assert fresh["id"] != release["id"] and fresh["validation_passed"] is True, fresh["validation_findings"]
    defects = client.get(pilot.url("/artefacts?type=Defect"), headers=pilot.po).json()
    assert {client.get(pilot.url(f"/artefacts/{d['id']}"), headers=pilot.po).json()["content"]["status"]
            for d in defects} == {"verified"}
    pilot.decide("RELEASE", pilot.headers["release.owner@ey.com"])
    assert pilot.project()["state"] == "RELEASE_READY"
