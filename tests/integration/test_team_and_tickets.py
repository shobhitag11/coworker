"""The delivery team, kickoff backlog and ticket tracking."""

from __future__ import annotations

import json

from ..conftest import SCENARIO
from .test_autonomous_build import USE_CASE


def _scenario(name: str) -> dict:
    return json.loads((SCENARIO / "responses" / f"{name}.json").read_text())


def _tickets(client, pilot, **params) -> list[dict]:
    return client.get(pilot.url("/tickets"), headers=pilot.po, params=params).json()


def _by_key(client, pilot) -> dict[str, dict]:
    return {t["key"]: t for t in _tickets(client, pilot)}


def test_team_is_designed_from_the_use_case_and_work_is_tracked_end_to_end(pilot, client):
    pilot.build(USE_CASE)
    assert pilot.project()["state"] == "RELEASE_READY"

    team = client.get(pilot.url("/team"), headers=pilot.po).json()
    assert [a["key"] for a in team] == [f"AGT-00{i}" for i in range(1, 8)]
    assert {a["capability"] for a in team} == {"delivery", "analysis", "architecture", "engineering", "testing",
                                               "specialist"}

    # The live feed introduces every member by name, one event each, before the summary line.
    intros = [e for e in pilot.events() if e["kind"] == "team" and "joined the team" in e["message"]]
    assert [e["data"]["agent"] for e in intros] == [a["key"] for a in team]
    assert all(a["name"] in e["message"] for a, e in zip(team, intros, strict=True))
    carlos = next(a for a in team if a["name"] == "Carlos Ruiz")
    assert carlos["workload"].get("DONE", 0) >= 4  # backend tasks he owns are finished

    everything = _tickets(client, pilot)
    epics = [t for t in everything if t["type"] == "epic"]
    assert [e["title"] for e in epics][0] == "Discovery" and len(epics) == 7
    assert all(e["status"] == "DONE" for e in epics)
    # Everything in this increment is done; only tasks planned for later milestones wait in the backlog.
    assert {t["status"] for t in everything} <= {"DONE", "BACKLOG"}
    assert all(t["task_key"] for t in everything if t["status"] == "BACKLOG")

    # Kickoff tickets carry the "how": approach and definition of done, written by the Delivery Lead.
    k4 = next(t for t in everything if t["title"].startswith("Design the data model"))
    detail = client.get(pilot.url(f"/tickets/{k4['key']}"), headers=pilot.po).json()
    assert detail["assignee"]["name"] == "Mei Lin" and detail["reporter"] == "Priya Nair"
    assert detail["approach"] and detail["definition_of_done"]
    assert detail["parent_key"] and [c["kind"] for c in detail["comments"]] == ["handoff"]
    assert "Handing over to" in detail["comments"][0]["body"]
    assert [e["field"] for e in detail["events"]][:3] == ["created", "status", "status"]

    # Planner tasks became tickets assigned to the right engineer, with commits linked.
    frontend = next(t for t in everything if t["task_key"] == "TASK-006")
    backend = next(t for t in everything if t["task_key"] == "TASK-004")
    assert frontend["assignee"]["name"] == "Aisha Khan" and backend["assignee"]["name"] == "Carlos Ruiz"
    task_detail = client.get(pilot.url(f"/tickets/{backend['key']}"), headers=pilot.po).json()
    assert task_detail["commits"] and task_detail["commits"][0]["key"].startswith("SC-")
    assert any(c["author_name"] == "Tom Becker" and "Verified by QA" in c["body"] for c in task_detail["comments"])
    assert [e["new_value"] for e in task_detail["events"] if e["field"] == "status"] == [
        "IN_PROGRESS", "IN_REVIEW", "DONE"]


def test_specialist_reviews_are_recorded_and_fed_to_later_prompts(pilot, client, provider):
    pilot.build(USE_CASE)
    reviews = [c for t in _tickets(client, pilot) if t["assignee"] and t["assignee"]["name"] == "Elena Petrova"
               for c in client.get(pilot.url(f"/tickets/{t['key']}"), headers=pilot.po).json()["comments"]
               if c["kind"] == "review"]
    assert len(reviews) == 3  # requirements, design and build checkpoints
    assert all(r["meta"]["recommendations"] for r in reviews)
    planner_prompt = [r for r in provider.requests if r.template_id == "planner.generate"][0].messages[-1].content
    assert "Validate the request category against the configured list" in planner_prompt
    assert any(e["kind"] == "review" for e in pilot.events())
    # The persona of the acting team member is part of the system prompt.
    system = [r for r in provider.requests if r.template_id == "business_analyst.generate"][0].messages[0].content
    assert "Daniel Okafor" in system and "Business Analyst" in system


def test_team_size_follows_the_use_case(pilot, client, overrides, provider):
    small = _scenario("delivery_lead.form_team")
    keep = {"AGT-001", "AGT-002", "AGT-003", "AGT-004", "AGT-006"}
    small["agents"] = [a for a in small["agents"] if a["key"] in keep]
    small["tickets"] = [t for t in small["tickets"] if t["assignee"] in keep]
    for ticket in small["tickets"]:
        ticket["depends_on"] = [d for d in ticket["depends_on"] if d in {t["ref"] for t in small["tickets"]}]
    overrides["delivery_lead.form_team"] = small
    plan = _scenario("planner.generate")
    for task in plan["tasks"]:
        task["assignee_ref"] = "AGT-004"
    overrides["planner.generate"] = plan
    pilot.build(USE_CASE)
    assert pilot.project()["state"] == "RELEASE_READY"
    assert len(client.get(pilot.url("/team"), headers=pilot.po).json()) == 5
    assert not [r for r in provider.requests if r.template_id == "reviewer.review"]  # no specialists, no reviews


def test_invalid_team_is_corrected_once_then_blocks(pilot, client, overrides, provider):
    bad = _scenario("delivery_lead.form_team")
    bad["agents"] = [a for a in bad["agents"] if a["capability"] != "testing"]
    bad["tickets"] = [t for t in bad["tickets"] if t["assignee"] != "AGT-006"]
    for ticket in bad["tickets"]:
        ticket["depends_on"] = [d for d in ticket["depends_on"] if d != "K10"]
    overrides["delivery_lead.form_team"] = bad
    pilot.build(USE_CASE)
    project = pilot.project()
    assert project["state"] == "BLOCKED" and "failed validation twice" in project["status_reason"]
    calls = [r for r in provider.requests if r.template_id == "delivery_lead.form_team"]
    assert len(calls) == 2 and "no 'testing' agent" in calls[1].messages[-1].content
    assert client.get(pilot.url("/team"), headers=pilot.po).json() == []


def test_blocked_stage_blocks_the_phase_tickets(pilot, client, overrides):
    plan = _scenario("planner.generate")
    plan["tasks"][2]["depends_on"] = ["TASK-999"]
    overrides["planner.generate"] = plan
    pilot.build(USE_CASE)
    assert pilot.project()["state"] == "BLOCKED"
    planning = [t for t in _tickets(client, pilot, phase="planning") if t["type"] != "epic"]
    assert planning and {t["status"] for t in planning} == {"BLOCKED"}


def test_people_can_comment_reassign_and_reprioritise_with_a_change_log(pilot, client):
    pilot.build(USE_CASE)
    key = next(t["key"] for t in _tickets(client, pilot) if t["task_key"] == "TASK-004")
    commented = client.post(pilot.url(f"/tickets/{key}/comments"), headers=pilot.po,
                            json={"body": "Please double-check the category list."})
    assert commented.status_code == 201 and commented.json()["comments"][-1]["author_type"] == "user"
    patched = client.patch(pilot.url(f"/tickets/{key}"), headers=pilot.po,
                           json={"priority": "highest", "assignee": "AGT-005"}).json()
    assert patched["priority"] == "highest" and patched["assignee"]["name"] == "Aisha Khan"
    fields = [(e["field"], e["new_value"]) for e in patched["events"]]
    assert ("priority", "highest") in fields and ("assignee", "Aisha Khan (Frontend Engineer)") in fields
    assert client.patch(pilot.url(f"/tickets/{key}"), headers=pilot.po, json={"assignee": "AGT-099"}).status_code == 404
    assert client.get(pilot.url("/tickets/NOPE-1"), headers=pilot.po).status_code == 404


def test_filters_export_and_handover_report(pilot, client):
    pilot.build(USE_CASE)
    assert {t["assignee"]["key"] for t in _tickets(client, pilot, agent="AGT-006")} == {"AGT-006"}
    assert {t["phase"] for t in _tickets(client, pilot, phase="design")} == {"design"}
    assert all(t["type"] == "task" for t in _tickets(client, pilot, type="task"))
    assert _tickets(client, pilot, q="data model")
    export = client.get(pilot.url("/tickets/export.csv"), headers=pilot.po)
    assert export.status_code == 200 and export.headers["content-type"].startswith("text/csv")
    rows = export.text.strip().splitlines()
    assert rows[0].startswith("key,type,title,status") and len(rows) > 20
    report = client.get(pilot.url("/report"), headers=pilot.po).text
    assert "# Handover report" in report and "Carlos Ruiz" in report and "Quality evidence" in report
    assert "How to run it" in report


def test_non_members_cannot_see_the_board(pilot, client):
    from ..conftest import login

    pilot.build(USE_CASE)
    outsider = login(client, "admin@ey.com")
    # admins may view; a user with no role on the project may not
    assert client.get(pilot.url("/team"), headers=outsider).status_code == 200
    qa = pilot.headers["qa@gds.ey.com"]
    assert client.get(pilot.url("/tickets"), headers=qa).status_code == 404  # not a member of this build
