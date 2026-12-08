"""Acceptance tests: one per user story of the complaint management app."""

AGENT = {"X-User-Id": "1"}
BILLING = {"X-User-Id": "3"}
OUTAGE = {"X-User-Id": "4"}
WATER = {"X-User-Id": "5"}
SUPERVISOR = {"X-User-Id": "7"}

COMPLAINT = {"customer_name": "Dana Whitmore", "contact": "dana@mail.example", "account_number": "AC-1",
             "category": "Billing", "severity": "high", "description": "Billed for a house we moved out of."}


def log(client, **overrides):
    return client.post("/api/complaints", headers=AGENT, json={**COMPLAINT, **overrides})


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_agent_logs_complaint_with_category_and_severity(client):
    response = log(client)
    assert response.status_code == 201
    body = response.json()
    assert body["reference"].startswith("CMP-") and body["status"] == "open"
    assert body["category"] == "Billing" and body["severity"] == "high" and body["logged_by"] == "Hannah Cole"


def test_each_category_is_assigned_to_its_resolution_team(client):
    for category in client.get("/api/config").json()["categories"]:
        assert log(client, category=category).json()["team"] == category


def test_logging_validates_input(client):
    assert log(client, category="Gardening").status_code == 422
    assert log(client, severity="urgent").status_code == 422
    assert log(client, description="too short").status_code == 422


def test_only_agents_log_complaints(client):
    assert client.post("/api/complaints", headers=BILLING, json=COMPLAINT).status_code == 403


def test_team_only_sees_its_own_queue(client):
    log(client)
    mine = client.get("/api/complaints", headers=BILLING).json()
    assert mine and all(c["team"] == "Billing" for c in mine)
    other = client.get("/api/complaints", headers=WATER).json()
    assert all(c["team"] == "Water Quality" for c in other)
    billing_id = mine[0]["id"]
    assert client.get(f"/api/complaints/{billing_id}", headers=WATER).status_code == 404


def test_team_updates_status_with_a_note(client):
    complaint = log(client).json()
    url = f"/api/complaints/{complaint['id']}/updates"
    started = client.post(url, headers=BILLING, json={"status": "in_progress", "note": "Checking the ledger"})
    assert started.status_code == 200 and started.json()["status"] == "in_progress"
    done = client.post(url, headers=BILLING, json={"status": "resolved", "note": "Refund issued"}).json()
    assert done["status"] == "resolved"
    assert [n["text"] for n in done["notes"]] == ["Checking the ledger", "Refund issued"]


def test_update_requires_a_note_and_a_valid_transition(client):
    complaint = log(client).json()
    url = f"/api/complaints/{complaint['id']}/updates"
    assert client.post(url, headers=BILLING, json={"status": "resolved", "note": ""}).status_code == 422
    assert client.post(url, headers=BILLING, json={"status": "closed", "note": "Done"}).status_code == 403
    client.post(url, headers=BILLING, json={"status": "resolved", "note": "Refund issued"})
    assert client.post(url, headers=SUPERVISOR, json={"status": "closed", "note": "Confirmed"}).json()["status"] == "closed"
    assert client.post(url, headers=SUPERVISOR, json={"status": "in_progress", "note": "Reopen"}).status_code == 409


def test_wrong_team_and_agents_cannot_update(client):
    complaint = log(client).json()
    url = f"/api/complaints/{complaint['id']}/updates"
    assert client.post(url, headers=OUTAGE, json={"status": "resolved", "note": "Not mine"}).status_code == 404
    assert client.post(url, headers=AGENT, json={"status": "resolved", "note": "Taking over"}).status_code == 403


def test_supervisor_sees_open_complaints_by_age_oldest_first(client):
    board = client.get("/api/supervisor/open", headers=SUPERVISOR).json()
    ages = [c["age_hours"] for c in board["complaints"]]
    assert ages == sorted(ages, reverse=True)
    assert board["total"] == len(ages) == 6  # seven seeded, one already resolved
    assert sum(b["count"] for b in board["buckets"]) == board["total"]
    assert board["complaints"][0]["reference"] == "CMP-0001"
    assert all(c["status"] in ("open", "in_progress") for c in board["complaints"])


def test_resolved_complaints_leave_the_supervisor_view(client):
    complaint = log(client).json()
    before = client.get("/api/supervisor/open", headers=SUPERVISOR).json()["total"]
    client.post(f"/api/complaints/{complaint['id']}/updates", headers=BILLING, json={"status": "resolved", "note": "Fixed"})
    assert client.get("/api/supervisor/open", headers=SUPERVISOR).json()["total"] == before - 1


def test_supervisor_view_is_restricted(client):
    assert client.get("/api/supervisor/open", headers=AGENT).status_code == 403
