"""Team memory: verified fixes become lessons, relevant lessons are recalled, people can curate them."""

from __future__ import annotations

import pytest

from coworker_execution import Finding
from coworker_orchestrator import memory
from coworker_orchestrator.stages import delivery

BROKEN = Finding("E2E_CHECK_FAILED", "blocking", "Staff request a loan: POST /api/loans -> 500")


@pytest.fixture()
def session(services):
    with services.session_factory() as db:
        yield db


def test_learn_confirms_duplicates_instead_of_copying(session):
    first = memory.learn(session, capability="engineering", project_key="A-001",
                         symptom="POST /api/loans returns 500 when the date range is empty",
                         fix="Validate the date range before saving the loan")
    again = memory.learn(session, capability="engineering", project_key="B-001",
                         symptom="POST /api/loans returns 500 for an empty date range",
                         fix="Validate the date range before saving the loan request")
    assert again.id == first.id and again.times_helped == 1


def test_recall_ranks_by_relevance_and_respects_curation(session):
    loans = memory.learn(session, capability="engineering", project_key="A-001",
                         symptom="POST /api/loans returns 500 when the date range is empty", fix="Validate dates first")
    css = memory.learn(session, capability="engineering", project_key="A-001",
                       symptom="Frontend build fails: missing stylesheet import", fix="Import styles.css in main.tsx")
    found = memory.recall(session, capability="engineering", query="POST /api/loans -> 500 empty date range")
    assert [x.id for x in found] == [loans.id] and found[0].times_used == 1
    assert memory.recall(session, capability="testing", query="POST /api/loans 500 date range") == []
    loans.disabled = True
    session.flush()
    assert memory.recall(session, capability="engineering", query="POST /api/loans 500 date range") == []
    css.pinned = True  # pinned lessons are always offered
    session.flush()
    assert [x.id for x in memory.recall(session, capability="engineering", query="unrelated words")] == [css.id]
    text = memory.as_prompt([css])
    assert "Import styles.css" in text and memory.as_prompt([]) == ""


@pytest.fixture()
def failing_twice(monkeypatch):
    calls = {"n": 0}

    def fake(ctx, repo, *, stories_text, feedback=None):
        calls["n"] += 1
        check = {"journey": "Staff request a loan", "passed": True, "evidence": "ok"}
        if calls["n"] <= 2:
            return [BROKEN], [{**check, "passed": False}], ""
        return [], [check] * 4, "works"

    monkeypatch.setattr(delivery, "run_verification", fake)


def test_rework_loop_learns_a_verified_lesson(pilot, client, overrides, failing_twice):
    for n in (1, 2):
        overrides[f"engineering.fix__review-{n}"] = {
            "summary": f"fix attempt {n}",
            "changes": [{"path": "backend/app/__init__.py", "action": "create", "content": f"# {n}\n"}]}
    pilot.through_planning()
    pilot.decide("DELIVERY_PLAN", pilot.headers["tech.lead@gds.ey.com"])
    assert pilot.project()["state"] == "QA"

    lessons = client.get("/api/lessons", headers=pilot.po).json()
    assert len(lessons) == 1
    lesson = lessons[0]
    assert lesson["capability"] == "engineering" and lesson["fix"] == "fix attempt 2"
    assert "POST /api/loans -> 500" in lesson["symptom"]
    assert lesson["failed_attempts"] == ["round 1: fix attempt 1"]  # what did not work is remembered too
    assert any(e["kind"] == "memory" and e["message"].startswith("Lesson learned") for e in pilot.events())

    summary = client.get("/api/lessons/summary", headers=pilot.po).json()
    assert summary["total"] == 1 and summary["by_capability"] == {"engineering": 1}
    assert summary["builds"][-1]["rework_rounds"] == 2


def test_lessons_can_be_pinned_disabled_and_deleted_by_admin(pilot, client, session):
    lesson = memory.learn(session, capability="engineering", project_key="X-001", symptom="Some failure happened here",
                          fix="Some fix was applied")
    session.commit()
    url = f"/api/lessons/{lesson.id}"
    patched = client.patch(url, headers=pilot.po, json={"pinned": True, "disabled": True}).json()
    assert patched["pinned"] is True and patched["disabled"] is True
    assert client.delete(url, headers=pilot.po).status_code == 403
    admin = client.post("/api/auth/dev-login", json={"email": "admin@ey.com"}).json()["access_token"]
    assert client.delete(url, headers={"Authorization": f"Bearer {admin}"}).status_code == 204
    assert client.get("/api/lessons", headers=pilot.po).json() == []
    assert client.patch("/api/lessons/missing", headers=pilot.po, json={"pinned": True}).status_code == 404
