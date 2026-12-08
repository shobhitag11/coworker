"""Acceptance tests: one per user story of the equipment loan tracker."""

from datetime import date, timedelta

STAFF = {"X-User-Id": "1"}
STAFF2 = {"X-User-Id": "2"}
MANAGER = {"X-User-Id": "4"}


def day(offset: int) -> str:
    return (date.today() + timedelta(days=offset)).isoformat()


def request(client, equipment_id, start, end, headers=STAFF, purpose="Lab work"):
    return client.post("/api/loans", headers=headers, json={
        "equipment_id": equipment_id, "start_date": day(start), "end_date": day(end), "purpose": purpose})


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_requires_identity(client):
    assert client.get("/api/loans").status_code == 401


def test_staff_can_browse_and_search_equipment(client):
    everything = client.get("/api/equipment").json()
    assert len(everything) >= 10
    found = client.get("/api/equipment", params={"q": "oscilloscope"}).json()
    assert [x["asset_tag"] for x in found] == ["EQ-1001"]
    assert all(x["category"] == "Inspection" for x in client.get("/api/equipment", params={"category": "Inspection"}).json())


def test_availability_status_is_visible(client):
    by_tag = {x["asset_tag"]: x for x in client.get("/api/equipment").json()}
    assert by_tag["EQ-1001"]["status"] == "overdue"
    assert by_tag["EQ-1008"]["status"] == "on_loan"
    assert by_tag["EQ-1012"]["status"] == "available"


def test_staff_requests_a_loan_that_starts_pending(client):
    response = request(client, 12, 2, 5)
    assert response.status_code == 201
    assert response.json()["status"] == "pending"
    mine = client.get("/api/loans", headers=STAFF).json()
    assert any(x["id"] == response.json()["id"] for x in mine)


def test_loan_dates_are_validated(client):
    assert request(client, 12, 5, 2).status_code == 422
    assert request(client, 12, -1, 2).status_code == 422
    assert request(client, 12, 1, 90).status_code == 422
    assert request(client, 999, 1, 2).status_code == 404


def test_cannot_request_item_already_on_approved_loan(client):
    assert request(client, 8, 0, 2).status_code == 409


def test_manager_approves_and_double_booking_is_prevented(client):
    first = request(client, 12, 2, 5).json()
    second = request(client, 12, 4, 7, headers=STAFF2).json()
    assert client.post(f"/api/loans/{first['id']}/decision", headers=MANAGER, json={"approve": True}).json()["status"] == "approved"
    clash = client.post(f"/api/loans/{second['id']}/decision", headers=MANAGER, json={"approve": True})
    assert clash.status_code == 409
    assert request(client, 12, 3, 4, headers=STAFF2).status_code == 409


def test_manager_rejects_with_reason_only(client):
    loan = request(client, 12, 2, 5).json()
    assert client.post(f"/api/loans/{loan['id']}/decision", headers=MANAGER, json={"approve": False}).status_code == 422
    done = client.post(f"/api/loans/{loan['id']}/decision", headers=MANAGER, json={"approve": False, "note": "Needed elsewhere"})
    assert done.json()["status"] == "rejected" and done.json()["decision_note"] == "Needed elsewhere"
    assert client.post(f"/api/loans/{loan['id']}/decision", headers=MANAGER, json={"approve": True}).status_code == 409


def test_staff_cannot_decide_or_see_everything(client):
    loan = request(client, 12, 2, 5).json()
    assert client.post(f"/api/loans/{loan['id']}/decision", headers=STAFF, json={"approve": True}).status_code == 403
    assert client.get("/api/loans", params={"scope": "all"}, headers=STAFF).status_code == 403
    assert client.get("/api/dashboard", headers=STAFF).status_code == 403


def test_overdue_dashboard_lists_late_loans_oldest_first(client):
    board = client.get("/api/dashboard", headers=MANAGER).json()
    assert [x["equipment"]["asset_tag"] for x in board["overdue"]] == ["EQ-1001", "EQ-1004"]
    assert [x["days_overdue"] for x in board["overdue"]] == [5, 2]
    assert board["counts"]["overdue"] == 2 and board["counts"]["pending"] == 2


def test_returning_removes_from_overdue(client):
    board = client.get("/api/dashboard", headers=MANAGER).json()
    loan_id = board["overdue"][0]["id"]
    assert client.post(f"/api/loans/{loan_id}/return", headers=MANAGER).json()["status"] == "returned"
    assert client.get("/api/dashboard", headers=MANAGER).json()["counts"]["overdue"] == 1
    assert client.post(f"/api/loans/{loan_id}/return", headers=MANAGER).status_code == 409
