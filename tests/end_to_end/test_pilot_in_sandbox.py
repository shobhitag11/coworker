"""End-to-end autonomous build with the real local sandbox and live preview.

The model is replaced by the fixture provider; everything else is real: the
full-stack scaffold, git, backend import + React typecheck/production build,
pytest acceptance tests, ruff, bandit, secret and dependency scans, release
archive, and a running preview container.
Requires the local toolchain (``make toolchain``).
"""

from __future__ import annotations

import io
import tarfile

import httpx
import pytest

from coworker_core.settings import Settings
from coworker_execution import build_sandbox
from coworker_execution.preview import PreviewManager
from coworker_execution.sandbox import SandboxUnavailable

pytestmark = pytest.mark.sandbox

USE_CASE = ("Build a data request management application: requesters submit data requests, missing information "
            "is flagged, requests are routed to data owners by category, approvers approve or reject with a reason.")


@pytest.fixture(autouse=True)
def real_toolchain(settings):
    """Tests use temporary data directories; the toolchain itself is the shared, installed one."""
    settings.toolchain_path = Settings().toolchain_dir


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


def test_autonomous_build_runs_in_sandbox_and_previews(pilot, client, services):
    pilot.build(USE_CASE)
    project = pilot.project()
    try:
        assert project["state"] == "RELEASE_READY", (project, "\n".join(e["message"] for e in pilot.events()[-14:]))

        executions = client.get(pilot.url("/artefacts?type=TestExecution"), headers=pilot.po).json()
        latest = client.get(pilot.url(f"/artefacts/{executions[-1]['id']}"), headers=pilot.po).json()["content"]
        assert latest["failed"] == 0 and latest["errors"] == 0 and latest["passed"] == 11
        assert all(g["passed"] for g in latest["gates"]), latest["gates"]
        assert {g["gate"] for g in latest["gates"]} >= {"BUILD", "TESTS", "SECURITY_SAST", "DEPENDENCIES"}

        events = pilot.events()
        verify = [e for e in events if e["kind"] == "verify"]
        platform = [e for e in verify if e["data"].get("source") == "platform"]
        assert {e["data"]["journey"] for e in platform} >= {"Backend is up (GET /api/health)",
                                                            "All scripts and styles of the page load"}
        assert all(e["data"]["passed"] for e in platform), platform  # real app, real page, real assets
        assert any(e["message"].startswith("End-to-end verification passed") for e in events)

        package_id = client.get(pilot.url("/artefacts?type=ReleasePackage"), headers=pilot.po).json()[0]["id"]
        package = client.get(pilot.url(f"/artefacts/{package_id}"), headers=pilot.po).json()["content"]
        with tarfile.open(fileobj=io.BytesIO(services.object_store.get(package["archive_storage_key"])),
                          mode="r:gz") as tar:
            names = set(tar.getnames())
            api_reference = tar.extractfile("docs/api-reference.md").read().decode()
        assert {"backend/app/main.py", "frontend/src/main.tsx", "frontend/package.json",
                "backend/tests/acceptance/test_approval.py", "docs/runbook.md"} <= names
        assert "/api/requests/{reference}/decision" in api_reference

        preview_events = [e for e in pilot.events() if e["kind"] == "preview"]
        assert preview_events, [e["message"] for e in pilot.events()[-10:]]
        url = preview_events[-1]["data"]["url"]
        assert client.get(pilot.url("/preview"), headers=pilot.po).json() == {"running": True, "url": url}
        assert httpx.get(f"{url}/api/health", timeout=5).json() == {"status": "ok"}
        created = httpx.post(f"{url}/api/requests", timeout=5,
                             headers={"X-User": "r@example.test", "X-Role": "requester"},
                             json={"title": "Test", "category": "outages"})
        assert created.status_code == 201 and created.json()["status"] == "CLARIFICATION_REQUIRED"

        # A change to the released version: analysed, built, regression-tested in the sandbox and released as 0.2.0.
        change = client.post(pilot.url("/changes"), headers=pilot.po, json={
            "title": "Filter the request list by urgency",
            "description": "Data owners want to filter the request list by urgency so they can handle urgent requests first.",
        })
        assert change.status_code == 201, change.text
        assert pilot.project()["state"] == "RELEASE_READY", pilot.project()
        executions = client.get(pilot.url("/artefacts?type=TestExecution"), headers=pilot.po).json()
        latest = client.get(pilot.url(f"/artefacts/{executions[-1]['id']}"), headers=pilot.po).json()["content"]
        assert latest["passed"] == 12 and latest["failed"] == 0 and latest["errors"] == 0, latest["results"]
        new_url = [e for e in pilot.events() if e["kind"] == "preview"][-1]["data"]["url"]
        headers = {"X-User": "r@example.test", "X-Role": "requester"}
        base = {"title": "T", "business_purpose": "Planning", "data_subject": "Consumption", "category": "outages",
                "date_range_start": "2024-01-01", "date_range_end": "2024-02-01", "requested_format": "csv"}
        for urgency in ("high", "low"):
            assert httpx.post(f"{new_url}/api/requests", json={**base, "urgency": urgency}, headers=headers,
                              timeout=5).status_code == 201
        filtered = httpx.get(f"{new_url}/api/requests?urgency=high", headers=headers, timeout=5).json()
        assert [r["urgency"] for r in filtered] == ["high"]  # the change is live in the preview
    finally:
        client.delete(pilot.url("/preview"), headers=pilot.po)
    assert client.get(pilot.url("/preview"), headers=pilot.po).json()["running"] is False
