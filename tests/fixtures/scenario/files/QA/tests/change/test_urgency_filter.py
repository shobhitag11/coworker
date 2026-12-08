"""US-011 - filter the request list by urgency."""

from tests.acceptance.conftest import REQUESTER


def test_filter_by_urgency(client, submit):
    """AC-011-1, AC-011-2: the list can be filtered and other urgencies are excluded."""
    submit({"urgency": "high", "title": "Urgent outage data"})
    submit({"urgency": "low", "title": "Background study"})
    everything = client.get("/api/requests", headers=REQUESTER).json()
    assert len(everything) == 2
    urgent = client.get("/api/requests?urgency=high", headers=REQUESTER).json()
    assert [r["urgency"] for r in urgent] == ["high"]
    assert client.get("/api/requests?urgency=normal", headers=REQUESTER).json() == []
