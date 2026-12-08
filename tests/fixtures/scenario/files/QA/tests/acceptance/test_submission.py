"""US-001 - submit a data request."""

from tests.acceptance.conftest import OTHER_REQUESTER, REQUESTER


def test_required_fields_are_validated(submit):
    """AC-001-1: required fields are validated."""
    response = submit({"business_purpose": None, "requested_format": None})
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "CLARIFICATION_REQUIRED"
    assert {m["field"] for m in body["missing_fields"]} == {"business_purpose", "requested_format"}

    invalid_range = submit({"date_range_start": "2024-05-01", "date_range_end": "2024-04-01"})
    assert invalid_range.status_code == 422

    unknown_category = submit({"category": "not-a-category"})
    assert unknown_category.status_code == 422


def test_unique_request_id_is_generated(submit):
    """AC-001-2: a unique request ID is generated."""
    first = submit().json()["reference"]
    second = submit().json()["reference"]
    assert first.startswith("DR-") and second.startswith("DR-")
    assert first != second


def test_requester_can_view_submitted_request(client, submit):
    """AC-001-3: the requester can view the submitted request."""
    reference = submit().json()["reference"]
    own = client.get(f"/api/requests/{reference}", headers=REQUESTER)
    assert own.status_code == 200
    assert own.json()["title"] == "Half-hourly consumption for network planning"
    listed = client.get("/api/requests", headers=REQUESTER).json()
    assert reference in [r["reference"] for r in listed]
    assert client.get(f"/api/requests/{reference}", headers=OTHER_REQUESTER).status_code == 404
