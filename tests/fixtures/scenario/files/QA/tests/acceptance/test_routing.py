"""US-003 - route requests to the correct queue."""

from tests.acceptance.conftest import DATA_OWNER


def test_routing_uses_configured_category_rules(client, submit):
    """AC-003-1: routing uses configured category and ownership rules."""
    body = submit({"category": "consumption"}).json()
    assert body["status"] == "AWAITING_APPROVAL"
    assert body["assigned_owner"] == "metering.data.owner@example.test"
    assert body["assigned_queue"] == "Metering Data"

    assets = submit({"category": "network-assets"}).json()
    assert assets["assigned_owner"] == "asset.data.owner@example.test"

    owner_view = client.get("/api/requests", headers=DATA_OWNER).json()
    assert [r["reference"] for r in owner_view] == [body["reference"]]


def test_unmatched_requests_enter_administrator_queue(submit):
    """AC-003-2: unmatched requests enter an administrator queue."""
    body = submit({"category": "customer-service"}).json()
    assert body["status"] == "ADMIN_QUEUE"
    assert body["assigned_queue"] == "Administrator"
    assert body["assigned_owner"] is None
