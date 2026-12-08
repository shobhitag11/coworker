"""US-004 - approve or reject a request."""

from datetime import datetime, timezone

from tests.acceptance.conftest import APPROVER, DATA_OWNER, REQUESTER


def test_only_authorised_roles_can_decide(client, submit):
    """AC-004-1: only authorised roles can decide."""
    reference = submit().json()["reference"]
    for headers in (REQUESTER, DATA_OWNER):
        denied = client.post(f"/api/requests/{reference}/decision",
                             json={"decision": "approve", "reason": "looks fine"}, headers=headers)
        assert denied.status_code == 403
    allowed = client.post(f"/api/requests/{reference}/decision",
                          json={"decision": "approve", "reason": "Purpose is legitimate."}, headers=APPROVER)
    assert allowed.status_code == 201
    assert allowed.json()["status"] == "APPROVED"


def test_decision_reason_is_recorded(client, submit):
    """AC-004-2: a reason is recorded."""
    reference = submit().json()["reference"]
    missing_reason = client.post(f"/api/requests/{reference}/decision",
                                 json={"decision": "reject", "reason": ""}, headers=APPROVER)
    assert missing_reason.status_code == 422
    rejected = client.post(f"/api/requests/{reference}/decision",
                           json={"decision": "reject", "reason": "Purpose does not justify half-hourly data."},
                           headers=APPROVER)
    assert rejected.status_code == 201
    body = rejected.json()
    assert body["status"] == "REJECTED"
    assert body["decisions"][0]["reason"] == "Purpose does not justify half-hourly data."
    assert body["decisions"][0]["decided_by"] == "approver@example.test"


def test_every_decision_is_timestamped(client, submit):
    """AC-004-3: every decision is timestamped."""
    reference = submit().json()["reference"]
    before = datetime.now(timezone.utc)
    body = client.post(f"/api/requests/{reference}/decision",
                       json={"decision": "approve", "reason": "Approved for planning."}, headers=APPROVER).json()
    decided_at = datetime.fromisoformat(body["decisions"][0]["decided_at"])
    if decided_at.tzinfo is None:
        decided_at = decided_at.replace(tzinfo=timezone.utc)
    assert decided_at >= before.replace(microsecond=0)
    second = client.post(f"/api/requests/{reference}/decision",
                         json={"decision": "reject", "reason": "Second decision"}, headers=APPROVER)
    assert second.status_code == 409
