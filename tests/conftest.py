"""Shared fixtures: isolated settings, database, services and API client per test."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from coworker_api.main import create_app
from coworker_core.db import Base, build_engine, build_session_factory
from coworker_core.object_store import LocalObjectStore
from coworker_core.settings import REPO_ROOT, Settings
from coworker_model_gateway import ModelGateway
from coworker_orchestrator.context import Services

from .fakes import FakeModelProvider, FakeSandbox

PILOT = REPO_ROOT / "pilots" / "data-request-management"
SCENARIO = REPO_ROOT / "tests" / "fixtures" / "scenario"
ANSWERS = json.loads((SCENARIO / "answers.json").read_text())
TEAM = {
    "architect@ey.com": "architect",
    "tech.lead@gds.ey.com": "technical_lead",
    "engineer@gds.ey.com": "engineer",
    "release.owner@ey.com": "release_owner",
    "qa@gds.ey.com": "qa",
}


@pytest.fixture()
def settings(tmp_path: Path) -> Settings:
    return Settings(
        environment="test", database_url=f"sqlite:///{tmp_path / 'coworker.db'}", data_dir=tmp_path / "var",
        jwt_secret="test-secret-" + "x" * 32, orchestrator_inline=True, job_retry_base_seconds=0,
    )


@pytest.fixture()
def sandbox() -> FakeSandbox:
    return FakeSandbox()


@pytest.fixture()
def overrides() -> dict:
    return {}


@pytest.fixture()
def provider(overrides):
    return FakeModelProvider(SCENARIO, overrides)


@pytest.fixture()
def services(settings: Settings, sandbox, provider) -> Services:
    engine = build_engine(settings.database_url)
    Base.metadata.create_all(engine)
    for directory in (settings.object_store_dir, settings.repositories_dir, settings.workspaces_dir):
        directory.mkdir(parents=True, exist_ok=True)
    return Services(settings=settings, session_factory=build_session_factory(engine),
                    gateway=ModelGateway(provider, schema_repair_attempts=1, retry_base_seconds=0),
                    sandbox=sandbox,
                    object_store=LocalObjectStore(settings.object_store_dir))


@pytest.fixture()
def client(services: Services) -> TestClient:
    return TestClient(create_app(services))


def login(client: TestClient, email: str) -> dict[str, str]:
    response = client.post("/api/auth/dev-login", json={"email": email})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


class Pilot:
    """Drives the README section 14 scenario through the public API."""

    def __init__(self, client: TestClient) -> None:
        self.client = client
        self.po = login(client, "product.owner@ey.com")
        self.headers = {email: login(client, email) for email in TEAM}
        self.project_id: str | None = None

    def url(self, path: str = "") -> str:
        return f"/api/projects/{self.project_id}{path}"

    def project(self) -> dict:
        return self.client.get(self.url(), headers=self.po).json()

    def create(self) -> dict:
        response = self.client.post("/api/projects", headers=self.po, json={
            "name": "Data Request Management",
            "problem_statement": (PILOT / "requirements" / "business-brief.md").read_text()[:4000],
            "desired_outcome": "Streamline the data request lifecycle with validated intake, routing, approval "
                               "and audit.",
            "target_users": "Requester, data owner, approver, administrator, auditor",
            "constraints": "Synthetic sample data only; no production data platforms.",
            "systems": "None in the pilot",
            "success_measures": "Time to triage; clarification rate; approval cycle time",
        })
        assert response.status_code == 201, response.text
        self.project_id = response.json()["id"]
        for email, role in TEAM.items():
            added = self.client.post(self.url("/members"), headers=self.po, json={"email": email, "role": role})
            assert added.status_code == 201, added.text
        return response.json()

    def upload_documents(self) -> None:
        for name in ("business-brief.md", "sample-request-form.md", "routing-rules.csv"):
            path = PILOT / "requirements" / name
            response = self.client.post(self.url("/documents"), headers=self.po,
                                        files={"file": (name, path.read_bytes())},
                                        data={"classification": "INTERNAL", "synthetic_or_approved": "true"})
            assert response.status_code == 201, response.text

    def discover(self) -> None:
        response = self.client.post(self.url("/actions/start-discovery"), headers=self.po)
        assert response.status_code == 200, response.text
        for question in self.client.get(self.url("/questions"), headers=self.po).json():
            answered = self.client.put(self.url(f"/questions/{question['id']}"), headers=self.po,
                                       json={"answer": ANSWERS[question["key"]]})
            assert answered.status_code == 200, answered.text
        response = self.client.post(self.url("/actions/submit-answers"), headers=self.po)
        assert response.status_code == 200, response.text

    def pending(self, gate: str) -> dict:
        approvals = self.client.get(self.url("/approvals"), headers=self.po).json()
        matching = [a for a in approvals if a["gate"] == gate and a["status"] == "PENDING"]
        assert matching, f"no pending {gate}; project={self.project()}"
        return matching[0]

    def decide(self, gate: str, headers: dict, decision: str = "APPROVED", reason: str | None = None) -> dict:
        approval = self.pending(gate)
        response = self.client.post(self.url(f"/approvals/{approval['id']}/decision"), headers=headers,
                                    json={"decision": decision, "reason": reason})
        assert response.status_code == 200, response.text
        return response.json()

    def through_planning(self) -> None:
        self.create()
        self.upload_documents()
        self.discover()
        self.decide("DISCOVERY_BRIEF", self.po)
        self.decide("REQUIREMENTS_BASELINE", self.po)
        self.decide("ARCHITECTURE", self.headers["architect@ey.com"])

    def build(self, use_case: str | None = None) -> dict:
        """Start an autonomous build from a free-text use case."""
        text = use_case or (PILOT / "requirements" / "business-brief.md").read_text()[:4000]
        response = self.client.post("/api/builds", headers=self.po, json={"use_case": text})
        assert response.status_code == 201, response.text
        self.project_id = response.json()["id"]
        return response.json()

    def events(self) -> list[dict]:
        return self.client.get(self.url("/events?limit=2000"), headers=self.po).json()

    def full_run(self) -> None:
        self.through_planning()
        self.decide("DELIVERY_PLAN", self.headers["tech.lead@gds.ey.com"])
        self.decide("CODE_MERGE", self.headers["engineer@gds.ey.com"])
        self.decide("RELEASE", self.headers["release.owner@ey.com"])


@pytest.fixture()
def pilot(client: TestClient) -> Pilot:
    return Pilot(client)
