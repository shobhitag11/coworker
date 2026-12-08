"""Changing an already released application: impact analysis, tickets, regression QA and a new version."""

from __future__ import annotations

import io
import json
import zipfile

from ..conftest import SCENARIO
from .test_autonomous_build import USE_CASE

CHANGE = {"title": "Filter the request list by urgency",
          "description": "Data owners want to filter the request list by urgency so they can handle urgent requests first.",
          "kind": "enhancement"}


def _tickets(client, pilot, **params):
    return client.get(pilot.url("/tickets"), headers=pilot.po, params=params).json()


def _zip_names(client, pilot, version):
    response = client.get(pilot.url(f"/download?version={version}"), headers=pilot.po)
    assert response.status_code == 200, response.text
    return zipfile.ZipFile(io.BytesIO(response.content)), response


def test_autonomous_change_is_analysed_built_tested_and_released_as_a_new_version(pilot, client):
    pilot.build(USE_CASE)
    assert pilot.project()["state"] == "RELEASE_READY" and "request_change" in pilot.project()["available_actions"]
    created = client.post(pilot.url("/changes"), headers=pilot.po, json=CHANGE)
    assert created.status_code == 201
    change = created.json()
    assert change["type"] == "change" and change["labels"] == ["change", "enhancement"]

    project = pilot.project()
    assert project["state"] == "RELEASE_READY" and project["increment"] == 2

    # The change ticket tracks the whole change: analysis, tasks, tests, release, commits and the version.
    detail = client.get(pilot.url(f"/tickets/{change['key']}"), headers=pilot.po).json()
    assert detail["status"] == "DONE" and detail["increment"] == 2
    assert [c["title"].split(" ")[0] for c in detail["children"]] == ["TASK-013", "Regression", "Document"]
    assert {c["status"] for c in detail["children"]} == {"DONE"}
    analysis = next(c for c in detail["comments"] if "Impact analysis" in c["body"])
    assert analysis["author_name"] == "Daniel Okafor" and "risk: low" in analysis["body"]
    assert any("Released as v0.2.0" in c["body"] for c in detail["comments"])
    task_ticket = next(t for t in _tickets(client, pilot) if t["task_key"] == "TASK-013")
    task = client.get(pilot.url(f"/tickets/{task_ticket['key']}"), headers=pilot.po).json()
    assert task["assignee"]["name"] == "Carlos Ruiz" and task["parent_key"] == change["key"]
    assert task["commits"] and "urgency" in task["commits"][0]["summary"].lower()

    # Regression: earlier tests are kept and re-run together with the new test.
    executions = client.get(pilot.url("/artefacts?type=TestExecution"), headers=pilot.po).json()
    latest = client.get(pilot.url(f"/artefacts/{executions[-1]['id']}"), headers=pilot.po).json()["content"]
    assert latest["passed"] == 12 and latest["failed"] == 0
    files = client.get(pilot.url("/files?ref=main"), headers=pilot.po).json()["files"]
    assert "backend/tests/acceptance/test_submission.py" in files and "backend/tests/acceptance/test_urgency_filter.py" in files

    # Both versions stay available, newest first, and downloadable independently.
    releases = client.get(pilot.url("/releases"), headers=pilot.po).json()
    assert [(r["version"], r["current"], r["change_ticket"]) for r in releases] == [("0.2.0", True, change["key"]),
                                                                                   ("0.1.0", False, None)]
    assert "Change request" in releases[0]["release_notes_md"] and change["key"] in releases[0]["release_notes_md"]
    v1, _ = _zip_names(client, pilot, "0.1.0")
    v2, response = _zip_names(client, pilot, "0.2.0")
    key = project["key"].lower()
    assert "urgency: str | None" not in v1.read(f"{key}/backend/app/api/requests.py").decode()
    assert "urgency: str | None" in v2.read(f"{key}/backend/app/api/requests.py").decode()
    assert "-0.2.0.zip" in response.headers["content-disposition"]
    audit = [e for e in client.get(pilot.url("/audit"), headers=pilot.po).json() if e["action"] == "change.requested"]
    assert audit and audit[0]["details"]["ticket"] == change["key"]


def test_change_requires_a_released_project_and_roles(pilot, client):
    pilot.create()
    assert client.post(pilot.url("/changes"), headers=pilot.po, json=CHANGE).status_code == 409
    assert client.post(pilot.url("/changes"), headers=pilot.po, json={**CHANGE, "title": "x"}).status_code == 422
    pilot.build(USE_CASE)
    engineer = pilot.headers["engineer@gds.ey.com"]
    assert client.post(pilot.url("/changes"), headers=engineer, json=CHANGE).status_code == 404  # not a member
    assert client.post(pilot.url("/changes"), headers=pilot.po, json={**CHANGE, "kind": "rewrite"}).status_code == 422


def test_invalid_change_analysis_is_revised_once_then_blocks(pilot, client, overrides):
    pilot.build(USE_CASE)
    bad = json.loads((SCENARIO / "responses" / "change_analyst.analyse.json").read_text())
    bad["tasks"][0]["key"] = "TASK-005"  # collides with an existing task
    overrides["change_analyst.analyse"] = bad
    client.post(pilot.url("/changes"), headers=pilot.po, json=CHANGE)
    project = pilot.project()
    assert project["state"] == "BLOCKED" and "still has blocking findings" in project["status_reason"]
    assert "KEY_COLLISION" in project["status_reason"]
    change = client.get(pilot.url("/changes"), headers=pilot.po).json()[0]
    assert change["status"] == "BLOCKED"


def test_supervised_change_needs_the_product_owner_then_normal_gates(pilot, client):
    pilot.full_run()  # supervised build released by people
    assert pilot.project()["state"] == "RELEASE_READY"
    change = client.post(pilot.url("/changes"), headers=pilot.po, json=CHANGE).json()
    project = pilot.project()
    assert project["state"] == "PLANNING" and project["pending_approvals"] == 1
    approval = pilot.pending("CHANGE_IMPACT")
    assert approval["required_role"] == "product_owner" and approval["validation_passed"] is True
    wrong = client.post(pilot.url(f"/approvals/{approval['id']}/decision"),
                        headers=pilot.headers["engineer@gds.ey.com"], json={"decision": "APPROVED"})
    assert wrong.status_code == 403
    pilot.decide("CHANGE_IMPACT", pilot.po)
    assert pilot.project()["state"] == "QA"  # development ran inline, QA and docs followed
    pilot.decide("CODE_MERGE", pilot.headers["engineer@gds.ey.com"])
    pilot.decide("RELEASE", pilot.headers["release.owner@ey.com"])
    assert pilot.project()["state"] == "RELEASE_READY"
    assert client.get(pilot.url(f"/tickets/{change['key']}"), headers=pilot.po).json()["status"] == "DONE"
    assert [r["version"] for r in client.get(pilot.url("/releases"), headers=pilot.po).json()] == ["0.2.0", "0.1.0"]


def test_changes_requested_on_the_impact_analysis_reruns_the_analysis(pilot, client, provider):
    pilot.full_run()
    client.post(pilot.url("/changes"), headers=pilot.po, json=CHANGE)
    pilot.decide("CHANGE_IMPACT", pilot.po, "CHANGES_REQUESTED", "Also cover the list page filter dropdown.")
    assert pilot.project()["state"] == "CHANGES_REQUESTED"
    revised = client.post(pilot.url("/actions/revise"), headers=pilot.po,
                          json={"feedback": "Also cover the list page filter dropdown."})
    assert revised.status_code == 200 and revised.json()["state"] == "PLANNING"
    calls = [r for r in provider.requests if r.template_id == "change_analyst.analyse"]
    assert len(calls) == 2 and "filter dropdown" in calls[1].messages[-1].content
    assert pilot.pending("CHANGE_IMPACT")["status"] == "PENDING"


def test_closed_project_can_be_reopened_by_a_change(pilot, client):
    pilot.full_run()
    assert client.post(pilot.url("/actions/close"), headers=pilot.po).json()["state"] == "CLOSED"
    assert "request_change" in pilot.project()["available_actions"]
    assert client.post(pilot.url("/changes"), headers=pilot.po, json=CHANGE).status_code == 201
    assert pilot.project()["state"] == "PLANNING"


def test_download_is_gated_on_a_smooth_build_and_changes_show_what_the_ai_changed(pilot, client):
    # A project whose build has not finished cannot be downloaded, and the reason is given.
    pilot.create()
    before = client.get(pilot.url("/download-status"), headers=pilot.po).json()
    assert before["ready"] is False and before["reasons"]
    refused = client.get(pilot.url("/download"), headers=pilot.po)
    assert refused.status_code == 409 and "went smoothly" in refused.text

    pilot.build(USE_CASE)
    ready = client.get(pilot.url("/download-status"), headers=pilot.po).json()
    assert ready == {"ready": True, "version": "0.1.0", "reasons": [], "released_versions": ["0.1.0"]}
    assert client.get(pilot.url("/download"), headers=pilot.po).status_code == 200

    # A bug fix and a code improvement are accepted change kinds; the new version shows exactly what changed.
    bug = client.post(pilot.url("/changes"), headers=pilot.po, json={
        **CHANGE, "title": "Urgent requests are listed last", "kind": "defect_fix",
        "description": "What happened: urgent requests appear at the bottom of the list. Expected: urgent first."})
    assert bug.status_code == 201 and bug.json()["labels"] == ["change", "defect_fix"]
    assert client.post(pilot.url("/changes"), headers=pilot.po,
                       json={**CHANGE, "kind": "code_improvement"}).status_code in (201, 409)
    changes = client.get(pilot.url("/releases/0.2.0/changes"), headers=pilot.po)
    assert changes.status_code == 200
    body = changes.json()
    assert body["compared_with"] == "0.1.0" and body["files"] and "diff --git" in body["patch"]
    assert all({"path", "status", "additions", "deletions"} <= set(f) for f in body["files"])
    assert client.get(pilot.url("/releases/9.9.9/changes"), headers=pilot.po).status_code == 404
