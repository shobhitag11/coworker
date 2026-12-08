"""The rework loop: failed end-to-end verification goes back to an engineer until the application works."""

from __future__ import annotations

import pytest

from coworker_execution import Finding
from coworker_orchestrator.stages import delivery

CHECK = {"journey": "Staff request a loan", "passed": True, "evidence": "POST /api/loans -> 201"}
BROKEN = Finding("E2E_CHECK_FAILED", "blocking", "Staff request a loan: POST /api/loans -> 500")


@pytest.fixture()
def verification(monkeypatch):
    """Scripted verification: ``failures`` broken runs, then a passing one. ``calls`` counts the runs."""
    state = {"failures": 2, "calls": 0, "feedback": []}

    def fake(ctx, repo, *, stories_text, feedback=None):
        state["calls"] += 1
        state["feedback"].append(feedback)
        if state["calls"] <= state["failures"]:
            return [BROKEN], [{**CHECK, "passed": False, "evidence": "POST /api/loans -> 500"}], ""
        return [], [CHECK] * 4, "all journeys work"

    monkeypatch.setattr(delivery, "run_verification", fake)
    return state


def test_failed_verification_is_reworked_until_it_passes(pilot, verification, overrides):
    for n in (1, 2):
        overrides[f"engineering.fix__review-{n}"] = {
            "summary": f"fix attempt {n}",
            "changes": [{"path": "backend/app/__init__.py", "action": "create", "content": f"# attempt {n}\n"}]}
    pilot.through_planning()
    pilot.decide("DELIVERY_PLAN", pilot.headers["tech.lead@gds.ey.com"])
    assert pilot.project()["state"] == "QA", pilot.project()
    assert verification["calls"] == 3  # two broken runs, then a pass
    assert verification["feedback"][0] is None
    assert "fix attempt 1" in verification["feedback"][2]  # later rounds know what was already tried
    messages = [e["message"] for e in pilot.events()]
    assert any("after 2 rework round(s)" in m for m in messages)
    assert any(m.startswith("End-to-end verification passed") for m in messages)


def test_verification_that_never_passes_blocks_the_release(pilot, verification, services):
    services.settings.max_rework_rounds = 2
    verification["failures"] = 99
    pilot.through_planning()
    pilot.decide("DELIVERY_PLAN", pilot.headers["tech.lead@gds.ey.com"])
    project = pilot.project()
    assert project["state"] == "BLOCKED", project
    assert "end-to-end verification failed" in project["status_reason"]
    assert verification["calls"] == 3  # the first run plus two rework rounds


def test_identical_failures_stop_the_loop_early(pilot, verification, services):
    services.settings.max_rework_rounds = 10
    services.settings.rework_stall_limit = 2
    verification["failures"] = 99
    pilot.through_planning()
    pilot.decide("DELIVERY_PLAN", pilot.headers["tech.lead@gds.ey.com"])
    assert pilot.project()["state"] == "BLOCKED"
    assert verification["calls"] == 3  # stopped after the same failure survived two rounds, not ten
    assert any("same problems remained" in e["message"] for e in pilot.events())
