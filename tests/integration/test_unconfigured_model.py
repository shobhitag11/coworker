"""Without an API key the platform runs, and builds fail with a clear message."""

import pytest

from coworker_model_gateway import UnconfiguredProvider


@pytest.fixture()
def provider():
    return UnconfiguredProvider("openai", "set COWORKER_OPENAI_API_KEY in .env and restart")


def test_build_fails_with_configuration_message(pilot, client):
    pilot.build("Build an internal tool to track equipment loans between teams, with due dates and returns.")
    project = pilot.project()
    assert project["state"] == "FAILED"
    assert "COWORKER_OPENAI_API_KEY" in project["status_reason"]
    assert any(e["kind"] == "error" and "COWORKER_OPENAI_API_KEY" in e["message"] for e in pilot.events())
