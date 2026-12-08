"""End-to-end journey through the server-rendered UI (US-001, US-002, US-004)."""


def _login(client, user, role):
    response = client.post("/identity", data={"user": user, "role": role}, follow_redirects=False)
    assert response.status_code == 303


def test_web_submission_clarification_and_approval_journey(client):
    """AC-001-1, AC-001-3, AC-002-2, AC-004-1: submit, clarify, view and decide through the UI."""
    _login(client, "requester.one@example.test", "requester")
    form = {"title": "Outage history", "business_purpose": "", "data_subject": "Unplanned outages (synthetic)",
            "category": "outages", "date_range_start": "2023-01-01", "date_range_end": "2023-12-31",
            "urgency": "high", "requested_format": "xlsx"}
    created = client.post("/requests/new", data=form, follow_redirects=False)
    assert created.status_code == 303
    detail_url = created.headers["location"]
    page = client.get(detail_url)
    assert "CLARIFICATION_REQUIRED" in page.text and "business_purpose" in page.text

    clarified = client.post(f"{detail_url}/details", data={"business_purpose": "Reliability reporting."},
                            follow_redirects=False)
    assert clarified.status_code == 303
    assert "AWAITING_APPROVAL" in client.get(detail_url).text

    _login(client, "approver@example.test", "approver")
    decided = client.post(f"{detail_url}/decision", data={"decision": "approve", "reason": "Reporting need."},
                          follow_redirects=False)
    assert decided.status_code == 303
    final = client.get(detail_url).text
    assert "APPROVED" in final and "Reporting need." in final
