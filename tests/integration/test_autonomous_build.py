"""Autonomous builds: a free-text use case becomes a released application with
no human decisions, while every gate, artefact and action is still recorded."""

from __future__ import annotations

import io
import json
import zipfile

from ..conftest import SCENARIO

USE_CASE = ("Build a data request management application for an energy utility: requesters submit data "
            "requests, missing information is flagged, requests are routed to data owners by category and "
            "approvers approve or reject them with a reason.")


def _scenario(name: str) -> dict:
    return json.loads((SCENARIO / "responses" / f"{name}.json").read_text())


def test_use_case_is_built_end_to_end_without_human_decisions(pilot, client):
    created = pilot.build(USE_CASE)
    assert created["autonomy"] == "autonomous"
    assert created["name"] == "Data request management application for an energy"
    project = pilot.project()
    assert project["state"] == "RELEASE_READY", project
    assert project["active_job"] is None

    approvals = client.get(pilot.url("/approvals"), headers=pilot.po).json()
    assert {a["gate"] for a in approvals if a["status"] == "APPROVED"} == {
        "DISCOVERY_BRIEF", "REQUIREMENTS_BASELINE", "ARCHITECTURE", "DELIVERY_PLAN", "CODE_MERGE", "RELEASE"}
    assert all(a["decided_by"] is None and "automatically" in a["decision_reason"]
               for a in approvals if a["status"] == "APPROVED")

    events = pilot.events()
    kinds = {e["kind"] for e in events}
    assert {"stage", "info", "agent", "file", "command", "commit", "test", "gate", "approval", "success"} <= kinds
    assert [e["id"] for e in events] == sorted(e["id"] for e in events)
    assert any(e["kind"] == "file" and e["data"].get("path") == "backend/app/services/routing.py" for e in events)
    later = client.get(pilot.url(f"/events?after={events[-5]['id']}"), headers=pilot.po).json()
    assert [e["id"] for e in later] == [e["id"] for e in events[-4:]]

    listing = client.get(pilot.url("/files"), headers=pilot.po).json()
    assert {"backend/app/main.py", "frontend/src/App.tsx", "backend/tests/acceptance/test_approval.py",
            "docs/user-guide.md"} <= set(listing["files"])
    source = client.get(pilot.url("/files/content"), headers=pilot.po,
                        params={"path": "backend/app/services/approvals.py"}).json()
    assert "def decide(" in source["content"]

    archive = client.get(pilot.url("/download"), headers=pilot.po)
    assert archive.status_code == 200 and archive.headers["content-type"] == "application/zip"
    names = zipfile.ZipFile(io.BytesIO(archive.content)).namelist()
    key = project["key"].lower()
    assert f"{key}/backend/app/main.py" in names and f"{key}/frontend/package.json" in names


def test_validation_failure_triggers_one_automatic_revision(pilot, overrides, provider):
    bad = _scenario("planner.generate")
    bad["tasks"][2]["depends_on"] = ["TASK-999"]
    overrides["planner.generate"] = [bad, _scenario("planner.generate")]
    pilot.build(USE_CASE)
    assert pilot.project()["state"] == "RELEASE_READY"
    planner_calls = [r for r in provider.requests if r.template_id == "planner.generate"]
    assert len(planner_calls) == 2
    assert "UNRESOLVED_REF" in planner_calls[1].messages[-1].content  # findings fed back as feedback
    assert any(e["kind"] == "warning" and "revising automatically" in e["message"] for e in pilot.events())


def test_validation_still_failing_after_revision_blocks(pilot, overrides):
    bad = _scenario("planner.generate")
    bad["tasks"][2]["depends_on"] = ["TASK-999"]
    overrides["planner.generate"] = bad
    pilot.build(USE_CASE)
    project = pilot.project()
    assert project["state"] == "BLOCKED"
    assert "still has blocking findings after an automatic revision" in project["status_reason"]
    assert {"retry"} <= set(project["available_actions"])
    assert any(e["kind"] == "error" and e["message"].startswith("Blocked") for e in pilot.events())


def test_short_use_case_is_rejected(pilot, client):
    response = client.post("/api/builds", headers=pilot.po, json={"use_case": "todo app"})
    assert response.status_code == 422


def test_supervised_build_waits_for_and_accepts_the_requesters_approvals(pilot, client):
    response = client.post("/api/builds", headers=pilot.po, json={"use_case": USE_CASE, "autonomy": "supervised"})
    assert response.status_code == 201
    pilot.project_id = response.json()["id"]
    assert pilot.project()["state"] == "DISCOVERY"
    # Supervised discovery asks clarifying questions first and waits for the answers.
    from tests.conftest import ANSWERS

    for question in client.get(pilot.url("/questions"), headers=pilot.po).json():
        client.put(pilot.url(f"/questions/{question['id']}"), headers=pilot.po,
                   json={"answer": ANSWERS[question["key"]]})
    assert client.post(pilot.url("/actions/submit-answers"), headers=pilot.po).status_code == 200
    for gate in ("DISCOVERY_BRIEF", "REQUIREMENTS_BASELINE", "ARCHITECTURE", "DELIVERY_PLAN", "CODE_MERGE",
                 "RELEASE"):
        approval = pilot.pending(gate)
        assert approval["can_decide"], gate  # the requester holds every approval role
        pilot.decide(gate, pilot.po)
    assert pilot.project()["state"] == "RELEASE_READY"
