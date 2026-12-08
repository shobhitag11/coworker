"""Shared fixtures: an isolated application and database per test."""

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

REQUESTER = {"X-User": "requester.one@example.test", "X-Role": "requester"}
OTHER_REQUESTER = {"X-User": "requester.two@example.test", "X-Role": "requester"}
APPROVER = {"X-User": "approver@example.test", "X-Role": "approver"}
DATA_OWNER = {"X-User": "metering.data.owner@example.test", "X-Role": "data_owner"}

COMPLETE_REQUEST = {
    "title": "Half-hourly consumption for network planning",
    "business_purpose": "Forecast peak demand for the 2025 network reinforcement plan.",
    "data_subject": "Half-hourly consumption (synthetic)",
    "category": "consumption",
    "geography": "North region",
    "date_range_start": "2024-01-01",
    "date_range_end": "2024-03-31",
    "granularity": "half-hourly",
    "urgency": "normal",
    "requested_format": "csv",
}


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture()
def submit(client):
    def _submit(overrides=None, headers=None):
        body = {**COMPLETE_REQUEST, **(overrides or {})}
        body = {k: v for k, v in body.items() if v is not None}
        return client.post("/api/requests", json=body, headers=headers or REQUESTER)

    return _submit
