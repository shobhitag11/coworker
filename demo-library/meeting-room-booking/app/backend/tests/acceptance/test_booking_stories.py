"""Acceptance tests: one per user story of the meeting room booking system."""

from datetime import date, timedelta

EMPLOYEE = {"X-User-Id": "1"}
OTHER = {"X-User-Id": "2"}
ADMIN = {"X-User-Id": "4"}


def future(days: int = 3) -> str:
    return (date.today() + timedelta(days=days)).isoformat()


def book(client, room=1, start="10:00", end="11:00", day=None, headers=EMPLOYEE, purpose="Design review"):
    return client.post("/api/bookings", headers=headers, json={
        "room_id": room, "day": day or future(), "start": start, "end": end, "purpose": purpose})


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_lists_rooms_with_capacity(client):
    rooms = client.get("/api/rooms").json()
    assert {r["name"] for r in rooms} >= {"Aurora", "Everest"}
    assert all(r["capacity"] > 0 for r in rooms)


def test_availability_by_day_shows_bookings_and_free_slots(client):
    book(client, room=1, start="10:00", end="11:00")
    board = client.get("/api/availability", params={"day": future()}).json()
    aurora = next(r for r in board["rooms"] if r["name"] == "Aurora")
    assert [(b["start"], b["end"]) for b in aurora["bookings"]] == [("10:00", "11:00")]
    assert "10:00" not in aurora["free_slots"] and "10:30" not in aurora["free_slots"]
    assert "09:30" in aurora["free_slots"] and "11:00" in aurora["free_slots"]
    assert len(aurora["free_slots"]) == 20 - 2


def test_availability_filters_by_capacity(client):
    rooms = client.get("/api/availability", params={"day": future(), "min_capacity": 10}).json()["rooms"]
    assert rooms and all(r["capacity"] >= 10 for r in rooms)


def test_book_a_slot_with_a_purpose(client):
    response = book(client)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "confirmed" and body["purpose"] == "Design review" and body["booked_by"]["name"] == "Nina Park"
    assert body["id"] in [b["id"] for b in client.get("/api/bookings", headers=EMPLOYEE).json()]


def test_double_booking_is_prevented(client):
    assert book(client, start="10:00", end="11:00").status_code == 201
    for start, end in [("10:00", "11:00"), ("10:30", "11:30"), ("09:30", "10:30"), ("09:00", "12:00")]:
        clash = book(client, start=start, end=end, headers=OTHER)
        assert clash.status_code == 409, (start, end)
        assert "already booked" in clash.json()["detail"]
    assert book(client, start="11:00", end="12:00", headers=OTHER).status_code == 201  # back to back is fine
    assert book(client, room=2, start="10:00", end="11:00", headers=OTHER).status_code == 201  # other room is fine


def test_booking_rules_are_validated(client):
    assert book(client, start="11:00", end="10:00").status_code == 422
    assert book(client, start="07:00", end="08:30").status_code == 422
    assert book(client, start="17:30", end="18:30").status_code == 422
    assert book(client, start="10:10", end="11:00").status_code == 422
    assert book(client, day=(date.today() - timedelta(days=1)).isoformat()).status_code == 422
    assert book(client, room=99).status_code == 404
    assert book(client, purpose="").status_code == 422


def test_cancel_own_booking_frees_the_slot(client):
    made = book(client).json()
    assert client.delete(f"/api/bookings/{made['id']}", headers=OTHER).status_code == 403
    assert client.delete(f"/api/bookings/{made['id']}", headers=EMPLOYEE).json()["status"] == "cancelled"
    assert client.delete(f"/api/bookings/{made['id']}", headers=EMPLOYEE).status_code == 409
    assert book(client, headers=OTHER).status_code == 201


def test_admin_can_cancel_any_booking(client):
    made = book(client).json()
    assert client.delete(f"/api/bookings/{made['id']}", headers=ADMIN).status_code == 200


def test_admin_manages_rooms(client):
    new = {"name": "Fuji", "capacity": 10, "floor": "Floor 4", "amenities": "Projector"}
    assert client.post("/api/rooms", headers=EMPLOYEE, json=new).status_code == 403
    created = client.post("/api/rooms", headers=ADMIN, json=new)
    assert created.status_code == 201
    room_id = created.json()["id"]
    assert client.post("/api/rooms", headers=ADMIN, json=new).status_code == 409
    changed = client.put(f"/api/rooms/{room_id}", headers=ADMIN, json={**new, "capacity": 14}).json()
    assert changed["capacity"] == 14
    assert book(client, room=room_id).status_code == 201
    assert client.post(f"/api/rooms/{room_id}/active", headers=ADMIN, json={"active": False}).status_code == 409
    retired = client.post(f"/api/rooms/{room_id}/active", headers=ADMIN,
                          json={"active": False, "cancel_future_bookings": True})
    assert retired.json()["active"] is False
    mine = client.get("/api/bookings", headers=EMPLOYEE).json()
    assert [b["status"] for b in mine if b["room"]["id"] == room_id] == ["cancelled"]
    assert room_id not in [r["id"] for r in client.get("/api/rooms").json()]
    assert book(client, room=room_id).status_code == 404


def test_requires_identity(client):
    assert client.get("/api/bookings").status_code == 401
