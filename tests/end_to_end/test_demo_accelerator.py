"""The three sample use cases build end to end from their recorded scenarios.

Only the model calls are recorded; the scaffold, git, builds, pytest, ruff, bandit, the end-to-end verification
against the running application and the preview are all real. Requires the local toolchain (``make toolchain``).
"""

from __future__ import annotations

from types import SimpleNamespace

import httpx
import pytest

from coworker_core.settings import Settings
from coworker_execution import build_sandbox
from coworker_execution.preview import PreviewManager
from coworker_execution.sandbox import SandboxUnavailable
from coworker_model_gateway import make_demo_provider
from coworker_orchestrator.accelerator import find_sample

pytestmark = pytest.mark.sandbox

SAMPLES = {  # slug -> (use case, acceptance tests, a path that must answer once the app runs)
    "equipment-loan-tracker": (
        "Build an equipment loan tracker for our engineering teams: staff can browse available equipment, request a "
        "loan with start and due dates, managers approve or reject requests, and everyone can see overdue loans on "
        "a dashboard.", 12, "/api/equipment"),
    "customer-complaints": (
        "Build a customer complaint management app for a utility: agents log complaints with category and severity, "
        "complaints are assigned to a resolution team by category, teams update status with notes, and supervisors "
        "see open complaints by age.", 12, "/api/config"),
    "meeting-room-booking": (
        "Build a meeting room booking system: employees see rooms and their availability by day, book a slot with a "
        "purpose, cannot double-book, can cancel their own bookings, and admins manage rooms and capacity.", 11,
        "/api/rooms"),
}


def _problems(events: list[dict]) -> str:
    """Verification and error messages of a build, for a readable failure."""
    lines = (f"{e['message']} {e['data'].get('evidence', '')}" for e in events
             if e["kind"] in ("verify", "error", "warning"))
    return "\n".join(lines)


@pytest.fixture(autouse=True)
def real_toolchain(settings):
    settings.toolchain_path = Settings().toolchain_dir


@pytest.fixture()
def provider(settings):
    def unavailable(*args):
        asked = getattr(args[0], "template_id", None) or (len(args[0]), [m.role for m in args[0]][-3:], args[0][1].content[:60])
        raise AssertionError(f"the live model must not be called for a sample use case: {asked}")
    live = SimpleNamespace(name="live", complete=unavailable, chat=unavailable)
    return make_demo_provider(live, settings.demo_library_dir, pace=0)


@pytest.fixture()
def sandbox(settings):
    runner = build_sandbox(settings)
    try:
        runner.ensure_available()
    except SandboxUnavailable as exc:
        pytest.skip(str(exc))
    return runner


@pytest.fixture()
def services(services, settings):
    services.preview = PreviewManager(settings.toolchain_dir, settings.previews_dir)
    settings.previews_dir.mkdir(parents=True, exist_ok=True)
    return services


def test_samples_are_recognised_and_other_use_cases_are_not(settings):
    for slug, (use_case, _, _) in SAMPLES.items():
        assert find_sample(settings, use_case) == slug
        assert find_sample(settings, use_case.replace("Build", "Please build").rstrip(".") + "!") == slug
    assert find_sample(settings, "Build an invoice approval workflow for the finance team with audit trail.") is None


@pytest.mark.parametrize("slug", SAMPLES)
def test_sample_builds_and_runs(slug, pilot, client, settings):
    use_case, test_count, probe = SAMPLES[slug]
    pilot.build(use_case)
    try:
        project = pilot.project()
        events = pilot.events()
        assert project["state"] == "RELEASE_READY", (project, _problems(events))
        assert any(e["message"].startswith("Pre-built accelerator") for e in events)

        executions = client.get(pilot.url("/artefacts?type=TestExecution"), headers=pilot.po).json()
        latest = client.get(pilot.url(f"/artefacts/{executions[-1]['id']}"), headers=pilot.po).json()["content"]
        assert latest["failed"] == 0 and latest["errors"] == 0 and latest["passed"] == test_count, latest
        assert all(g["passed"] for g in latest["gates"]), latest["gates"]

        journeys = [e for e in events if e["kind"] == "verify" and "journey" in e["data"]]
        assert journeys and all(e["data"]["passed"] for e in journeys), [e["message"] for e in journeys]
        assert sum(1 for e in journeys if e["data"].get("source") != "platform") == 4  # the four recorded journeys

        url = [e for e in events if e["kind"] == "preview"][-1]["data"]["url"]
        assert httpx.get(f"{url}/api/health", timeout=5).json() == {"status": "ok"}
        assert httpx.get(f"{url}{probe}", headers={"X-User-Id": "1"}, timeout=5).status_code == 200
        assert "<div id=\"root\">" in httpx.get(url, timeout=5).text
    finally:
        client.delete(pilot.url("/preview"), headers=pilot.po)
