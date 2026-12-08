"""Workflow tests (README section 12.3): missing information, rejected
approvals, revisions, retries, failures, cancellation, pause/resume, fix loops
and policy violations."""

from __future__ import annotations

import json

from ..conftest import SCENARIO
from ..fakes import transient


def _scenario(name: str) -> dict:
    return json.loads((SCENARIO / "responses" / f"{name}.json").read_text())




def _jobs(client, pilot):
    return client.get(pilot.url("/jobs"), headers=pilot.po).json()


# --------------------------------------------------------------------------- discovery


def test_brief_approval_waits_for_blocking_answers(pilot, client):
    pilot.create()
    client.post(pilot.url("/actions/start-discovery"), headers=pilot.po)
    assert "submit_answers" not in pilot.project()["available_actions"]
    questions = client.get(pilot.url("/questions"), headers=pilot.po).json()
    gate = [g for g in client.get(pilot.url("/quality-gates"), headers=pilot.po).json()
            if g["gate"] == "DISCOVERY_VALIDATION"][0]
    assert not gate["passed"]  # blocking open issues in the first brief
    assert {f["code"] for f in gate["findings"]} == {"BLOCKING_OPEN_ISSUE"}
    blocking = [q for q in questions if q["blocking"]]
    client.put(pilot.url(f"/questions/{blocking[0]['id']}"), headers=pilot.po, json={"answer": "partial answer"})
    assert "submit_answers" in pilot.project()["available_actions"]
    assert not [a for a in client.get(pilot.url("/approvals"), headers=pilot.po).json() if a["status"] == "PENDING"]


def test_submit_answers_requires_an_answer(pilot, client):
    pilot.create()
    client.post(pilot.url("/actions/start-discovery"), headers=pilot.po)
    response = client.post(pilot.url("/actions/submit-answers"), headers=pilot.po)
    assert response.status_code == 400


# --------------------------------------------------------------------------- approvals


def test_changes_requested_then_revised_with_feedback_and_previous_version(pilot, client, provider):
    pilot.create()
    pilot.upload_documents()
    pilot.discover()
    pilot.decide("DISCOVERY_BRIEF", pilot.po)
    missing_reason = client.post(pilot.url(f"/approvals/{pilot.pending('REQUIREMENTS_BASELINE')['id']}/decision"),
                                 headers=pilot.po, json={"decision": "CHANGES_REQUESTED"})
    assert missing_reason.status_code == 400

    pilot.decide("REQUIREMENTS_BASELINE", pilot.po, "CHANGES_REQUESTED", "Split REQ-005 into approve and reject.")
    project = pilot.project()
    assert project["state"] == "CHANGES_REQUESTED" and project["pending_revision_gate"] == "REQUIREMENTS_BASELINE"
    assert "revise" in project["available_actions"]

    revised = client.post(pilot.url("/actions/revise"), headers=pilot.po,
                          json={"feedback": "Split REQ-005 into approve and reject."})
    assert revised.status_code == 200 and revised.json()["state"] == "REQUIREMENTS_REVIEW"
    ba_requests = [r for r in provider.requests if r.template_id == "business_analyst.generate"]
    assert len(ba_requests) == 2
    prompt = ba_requests[-1].messages[-1].content
    assert "Split REQ-005 into approve and reject." in prompt
    assert "Previous version (revise it; keep keys stable)" in prompt
    approvals = client.get(pilot.url("/approvals"), headers=pilot.po).json()
    assert [a["status"] for a in approvals if a["gate"] == "REQUIREMENTS_BASELINE"] == ["PENDING",
                                                                                      "CHANGES_REQUESTED"]


def test_rejected_gate_regenerates_without_previous_version(pilot, client, provider):
    pilot.create()
    pilot.discover()
    pilot.decide("DISCOVERY_BRIEF", pilot.po)
    pilot.decide("REQUIREMENTS_BASELINE", pilot.po)
    pilot.decide("ARCHITECTURE", pilot.headers["architect@ey.com"], "REJECTED", "Wrong deployment model.")
    client.post(pilot.url("/actions/revise"), headers=pilot.po, json={"feedback": "Use a single container."})
    prompt = [r for r in provider.requests if r.template_id == "solution_architect.generate"][-1].messages[-1].content
    assert "Use a single container." in prompt and "Previous version" not in prompt
    assert pilot.project()["state"] == "ARCHITECTURE_REVIEW"


def test_only_the_required_role_can_decide(pilot, client):
    pilot.through_planning()
    approval = pilot.pending("DELIVERY_PLAN")
    for headers in (pilot.po, pilot.headers["engineer@gds.ey.com"]):
        response = client.post(pilot.url(f"/approvals/{approval['id']}/decision"), headers=headers,
                               json={"decision": "APPROVED"})
        assert response.status_code == 403
    denied = [e for e in client.get(pilot.url("/audit"), headers=pilot.po).json()
              if e["action"] == "auth.access_denied"]
    assert len(denied) == 2


def test_human_edit_refreshes_approval_and_old_request_cannot_be_used(pilot, client):
    pilot.create()
    pilot.discover()
    pilot.decide("DISCOVERY_BRIEF", pilot.po)
    old = pilot.pending("REQUIREMENTS_BASELINE")
    story = [a for a in client.get(pilot.url("/artefacts?type=UserStory"), headers=pilot.po).json()
             if a["key"] == "US-001"][0]
    detail = client.get(pilot.url(f"/artefacts/{story['id']}"), headers=pilot.po).json()
    assert detail["editable"] is True
    content = {**detail["content"], "title": "Submit a data request online"}
    edited = client.put(pilot.url(f"/artefacts/{story['id']}"), headers=pilot.po,
                        json={"content": content, "note": "clearer title"})
    assert edited.status_code == 200
    body = edited.json()
    assert body["current_version"] == 2 and body["versions"][-1]["created_by_type"] == "user"
    assert body["status"] == "VALIDATED"  # revalidated after the edit

    stale = client.post(pilot.url(f"/approvals/{old['id']}/decision"), headers=pilot.po,
                        json={"decision": "APPROVED"})
    assert stale.status_code == 409
    fresh = pilot.pending("REQUIREMENTS_BASELINE")
    assert fresh["id"] != old["id"] and "refreshed after edit" in fresh["summary"]
    assert pilot.decide("REQUIREMENTS_BASELINE", pilot.po)["status"] == "APPROVED"


def test_edit_rules(pilot, client):
    pilot.create()
    pilot.discover()
    pilot.decide("DISCOVERY_BRIEF", pilot.po)
    story = [a for a in client.get(pilot.url("/artefacts?type=UserStory"), headers=pilot.po).json()][0]
    content = client.get(pilot.url(f"/artefacts/{story['id']}"), headers=pilot.po).json()["content"]
    bad_schema = client.put(pilot.url(f"/artefacts/{story['id']}"), headers=pilot.po,
                            json={"content": {**content, "priority": "urgent"}})
    assert bad_schema.status_code == 422
    new_key = client.put(pilot.url(f"/artefacts/{story['id']}"), headers=pilot.po,
                         json={"content": {**content, "key": "US-099"}})
    assert new_key.status_code == 400
    viewer = client.put(pilot.url(f"/artefacts/{story['id']}"), headers=pilot.headers["engineer@gds.ey.com"],
                        json={"content": content})
    assert viewer.status_code == 403


def test_blocking_validation_prevents_approval(pilot, client, overrides):
    plan = _scenario("planner.generate")
    plan["tasks"][2]["depends_on"] = ["TASK-999"]
    overrides["planner.generate"] = plan
    pilot.through_planning()
    approval = pilot.pending("DELIVERY_PLAN")
    assert approval["validation_passed"] is False
    assert any(f["code"] == "UNRESOLVED_REF" for f in approval["validation_findings"])
    response = client.post(pilot.url(f"/approvals/{approval['id']}/decision"),
                           headers=pilot.headers["tech.lead@gds.ey.com"], json={"decision": "APPROVED"})
    assert response.status_code == 409
    tasks = client.get(pilot.url("/artefacts?type=EngineeringTask"), headers=pilot.po).json()
    assert {t["status"] for t in tasks} == {"GENERATED"}


# --------------------------------------------------------------------------- failures and retries


def test_transient_model_errors_are_retried_by_the_gateway(pilot, client, overrides, provider):
    overrides["business_analyst.generate"] = [transient(), transient(), _scenario("business_analyst.generate")]
    pilot.create()
    pilot.discover()
    pilot.decide("DISCOVERY_BRIEF", pilot.po)
    assert pilot.project()["state"] == "REQUIREMENTS_REVIEW"
    ba_job = [j for j in _jobs(client, pilot) if j["job_type"] == "business_analysis"][0]
    assert ba_job["status"] == "SUCCEEDED" and ba_job["attempts"] == 1
    assert len([r for r in provider.requests if r.template_id == "business_analyst.generate"]) == 3


def test_errors_beyond_gateway_retries_use_job_retries_then_escalate(pilot, client, overrides):
    # Each job attempt makes 4 provider calls (1 + 3 gateway retries); 3 job attempts = 12 failures.
    overrides["solution_architect.generate"] = [transient() for _ in range(12)] + [
        _scenario("solution_architect.generate")]
    pilot.create()
    pilot.discover()
    pilot.decide("DISCOVERY_BRIEF", pilot.po)
    pilot.decide("REQUIREMENTS_BASELINE", pilot.po)
    project = pilot.project()
    assert project["state"] == "FAILED" and project["previous_state"] == "REQUIREMENTS_APPROVED"
    assert "TransientModelError" in project["status_reason"]
    retries = [e for e in client.get(pilot.url("/audit"), headers=pilot.po).json()
               if e["action"] == "job.retry_scheduled"]
    assert len(retries) == 2
    failed_calls = [e for e in client.get(pilot.url("/agent-executions"), headers=pilot.po).json()
                    if e["status"] == "FAILED"]
    assert len(failed_calls) == 3  # failed calls stay auditable after rollback
    assert "retry" in project["available_actions"]
    retried = client.post(pilot.url("/actions/retry"), headers=pilot.po)
    assert retried.status_code == 200 and retried.json()["state"] == "ARCHITECTURE_REVIEW"


def test_invalid_model_output_fails_after_repair_attempt(pilot, client, overrides):
    overrides["planner.generate"] = "not json"
    pilot.through_planning()
    project = pilot.project()
    assert project["state"] == "FAILED" and "ModelOutputError" in project["status_reason"]
    planner_calls = [e for e in client.get(pilot.url("/agent-executions"), headers=pilot.po).json()
                     if e["capability"] == "planner"]
    # Not transient: one job attempt, one recorded (failed) execution covering the repair attempt.
    assert [c["status"] for c in planner_calls] == ["FAILED"]
    assert "invalid after 2 attempts" in planner_calls[0]["error"]
    planning_job = [j for j in _jobs(client, pilot) if j["job_type"] == "planning"][0]
    assert planning_job["attempts"] == 1 and planning_job["status"] == "FAILED"


# --------------------------------------------------------------------------- control


def test_cancel_stops_the_workflow(pilot, client):
    pilot.create()
    pilot.discover()
    cancelled = client.post(pilot.url("/actions/cancel"), headers=pilot.po, json={"reason": "pilot descoped"})
    assert cancelled.json()["state"] == "CANCELLED"
    assert cancelled.json()["available_actions"] == []
    assert {a["status"] for a in client.get(pilot.url("/approvals"), headers=pilot.po).json()} == {"SUPERSEDED"}
    approval = client.get(pilot.url("/approvals"), headers=pilot.po).json()[0]
    response = client.post(pilot.url(f"/approvals/{approval['id']}/decision"), headers=pilot.po,
                           json={"decision": "APPROVED"})
    assert response.status_code == 409


def test_paused_project_does_not_run_jobs_until_resumed(pilot, client):
    pilot.create()
    pilot.discover()
    client.post(pilot.url("/actions/pause"), headers=pilot.po)
    pilot.decide("DISCOVERY_BRIEF", pilot.po)
    project = pilot.project()
    assert project["paused"] and project["state"] == "DISCOVERY"
    assert project["active_job"]["job_type"] == "business_analysis"
    assert project["active_job"]["status"] == "QUEUED"
    resumed = client.post(pilot.url("/actions/resume"), headers=pilot.po)
    assert resumed.json()["state"] == "REQUIREMENTS_REVIEW" and resumed.json()["active_job"] is None


def _rejections(pilot) -> list[str]:
    return [e["message"] for e in pilot.events() if e["kind"] == "warning" and "Rejected write" in e["message"]]


def test_unsafe_paths_are_refused_inside_the_agent_loop(pilot, client, overrides, services):
    overrides["engineering.task__TASK-002"] = {
        "summary": "escape", "changes": [{"path": "backend/../../outside.py", "action": "create", "content": "x = 1"},
                                         {"path": ".github/workflows/x.yml", "action": "create", "content": "a: 1"}]}
    pilot.through_planning()
    pilot.decide("DELIVERY_PLAN", pilot.headers["tech.lead@gds.ey.com"])
    tool_results = [m.content for chat in services.gateway.provider.chats for m in chat if m.role == "tool"]
    assert any("invalid path" in r for r in tool_results)
    assert any("write rejected by policy" in r for r in tool_results)
    assert len(_rejections(pilot)) == 1
    files = client.get(pilot.url("/files"), headers=pilot.po).json()["files"]
    assert not any(f.startswith(".github") or f.endswith("outside.py") for f in files)


def test_secret_in_generated_code_is_rejected(pilot, client, overrides):
    overrides["engineering.task__TASK-002"] = {
        "summary": "leak", "changes": [{"path": "backend/app/settings.py", "action": "create",
                                        "content": 'API_KEY = "sk-' + "a" * 40 + '"'}]}
    pilot.through_planning()
    pilot.decide("DELIVERY_PLAN", pilot.headers["tech.lead@gds.ey.com"])
    assert any("appears to contain secrets" in m for m in _rejections(pilot))
    files = client.get(pilot.url("/files"), headers=pilot.po).json()["files"]
    assert "backend/app/settings.py" not in files


