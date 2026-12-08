"""US-002 - identify missing information."""

from tests.acceptance.conftest import REQUESTER


def test_missing_fields_are_shown_with_explanations(submit):
    """AC-002-1: missing fields are shown with explanations."""
    body = submit({"data_subject": None, "category": None}).json()
    missing = {m["field"]: m["explanation"] for m in body["missing_fields"]}
    assert set(missing) == {"data_subject", "category"}
    assert all(len(text) > 10 for text in missing.values())


def test_request_stays_in_clarification_until_details_supplied(client, submit):
    """AC-002-2: the request remains in clarification status until required details are supplied."""
    reference = submit({"business_purpose": None, "requested_format": None}).json()["reference"]

    partial = client.patch(f"/api/requests/{reference}", json={"business_purpose": "Network planning study."},
                           headers=REQUESTER)
    assert partial.status_code == 200
    assert partial.json()["status"] == "CLARIFICATION_REQUIRED"
    assert [m["field"] for m in partial.json()["missing_fields"]] == ["requested_format"]

    complete = client.patch(f"/api/requests/{reference}", json={"requested_format": "json"}, headers=REQUESTER)
    assert complete.status_code == 200
    assert complete.json()["status"] == "AWAITING_APPROVAL"
    assert complete.json()["missing_fields"] == []

    again = client.patch(f"/api/requests/{reference}", json={"title": "Changed"}, headers=REQUESTER)
    assert again.status_code == 409
