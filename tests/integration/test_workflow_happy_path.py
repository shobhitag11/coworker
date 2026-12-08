"""Workflow test: README section 14 demonstration end to end through the API
(fake sandbox; the toolchain-backed run is in tests/end_to_end)."""

from __future__ import annotations


def test_full_pilot_workflow_reaches_release_ready_and_closes(pilot, client):
    pilot.create()
    assert pilot.project()["state"] == "DRAFT"
    pilot.upload_documents()
    documents = client.get(pilot.url("/documents"), headers=pilot.po).json()
    assert [d["status"] for d in documents] == ["PROCESSED"] * 3

    # Discovery asks blocking questions, so no approval is requested yet.
    client.post(pilot.url("/actions/start-discovery"), headers=pilot.po)
    project = pilot.project()
    assert project["state"] == "DISCOVERY"
    questions = client.get(pilot.url("/questions"), headers=pilot.po).json()
    assert len(questions) == 6 and sum(q["blocking"] for q in questions) == 3
    assert not [a for a in client.get(pilot.url("/approvals"), headers=pilot.po).json() if a["status"] == "PENDING"]

    for question in questions:
        from tests.conftest import ANSWERS

        client.put(pilot.url(f"/questions/{question['id']}"), headers=pilot.po,
                   json={"answer": ANSWERS[question["key"]]})
    client.post(pilot.url("/actions/submit-answers"), headers=pilot.po)
    brief_approval = pilot.pending("DISCOVERY_BRIEF")
    assert brief_approval["validation_passed"] is True

    pilot.decide("DISCOVERY_BRIEF", pilot.po)
    assert pilot.project()["state"] == "REQUIREMENTS_REVIEW"
    pilot.decide("REQUIREMENTS_BASELINE", pilot.po)
    assert pilot.project()["state"] == "ARCHITECTURE_REVIEW"
    pilot.decide("ARCHITECTURE", pilot.headers["architect@ey.com"])
    assert pilot.project()["state"] == "PLANNING"
    pilot.decide("DELIVERY_PLAN", pilot.headers["tech.lead@gds.ey.com"])

    # Development, QA and documentation ran inline; the merge gate is pending.
    project = pilot.project()
    assert project["state"] == "QA", project
    merge = pilot.pending("CODE_MERGE")
    assert merge["validation_passed"] is True
    pilot.decide("CODE_MERGE", pilot.headers["engineer@gds.ey.com"])
    assert pilot.project()["state"] == "RELEASE_REVIEW"
    release = pilot.pending("RELEASE")
    assert release["validation_passed"] is True, release["validation_findings"]
    pilot.decide("RELEASE", pilot.headers["release.owner@ey.com"])
    assert pilot.project()["state"] == "RELEASE_READY"

    packages = client.get(pilot.url("/artefacts?type=ReleasePackage"), headers=pilot.po).json()
    assert [p["status"] for p in packages] == ["RELEASED"]
    closed = client.post(pilot.url("/actions/close"), headers=pilot.po)
    assert closed.json()["state"] == "CLOSED"


def test_traceability_and_metrics_after_full_run(pilot, client):
    pilot.full_run()
    trace = client.get(pilot.url("/traceability"), headers=pilot.po).json()
    coverage = trace["coverage"]
    assert coverage["requirements_with_stories_pct"] == 100.0
    assert coverage["stories_with_acceptance_criteria_pct"] == 100.0
    assert coverage["stories_with_tasks_pct"] == 100.0
    assert coverage["in_scope_acceptance_criteria_passing_pct"] == 100.0
    slice_rows = [r for r in trace["rows"] if r["story"] == "US-004"]
    assert slice_rows and all(r["source_changes"] for r in slice_rows)
    assert all(set(r["test_outcomes"].values()) == {"passed"} for r in slice_rows)

    metrics = client.get(pilot.url("/metrics"), headers=pilot.po).json()
    assert metrics["build_success_rate_pct"] == 100.0
    assert metrics["test_pass_rate_pct"] == 100.0
    assert metrics["human_interventions"]["approval_decisions"] == 6
    capabilities = {row["capability"] for row in metrics["cost_and_latency_by_capability"]}
    assert capabilities == {"delivery_lead", "discovery", "business_analyst", "solution_architect", "planner",
                            "specialist", "engineering", "qa", "documentation"}


def test_every_model_call_and_tool_is_recorded(pilot, client):
    pilot.full_run()
    executions = client.get(pilot.url("/agent-executions"), headers=pilot.po).json()
    assert executions and all(e["status"] == "SUCCEEDED" for e in executions)
    assert all(e["provider"] == "scripted" and e["template_version"] and len(e["template_hash"]) == 64
               for e in executions)
    tools = {t["tool"] for t in client.get(pilot.url("/tool-invocations"), headers=pilot.po).json()}
    assert {"git.prepare_workspace", "template.scaffold", "git.commit", "sandbox.run", "scan.secrets",
            "scan.dependencies", "git.merge", "git.archive"} <= tools
    actions = {e["action"] for e in client.get(pilot.url("/audit?limit=2000"), headers=pilot.po).json()}
    assert {"project.created", "document.uploaded", "approval.requested", "approval.decided",
            "artefact.version_created", "agent.executed", "tool.invoked", "quality_gate.evaluated"} <= actions
