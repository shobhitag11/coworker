"""Demo data, created once on an empty database. Dates are relative to today."""

from datetime import date, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Booking, Room, User

USERS = [
    ("Nina Park", "nina.park@example.com", "employee"),
    ("Luca Moretti", "luca.moretti@example.com", "employee"),
    ("Zara Ahmed", "zara.ahmed@example.com", "employee"),
    ("Oliver Grant", "oliver.grant@example.com", "admin"),
]

ROOMS = [
    ("Aurora", 4, "Floor 1", "Whiteboard, TV screen"),
    ("Borealis", 8, "Floor 1", "Video conferencing, whiteboard"),
    ("Cascade", 12, "Floor 2", "Projector, video conferencing"),
    ("Delta", 6, "Floor 2", "TV screen, standing desk"),
    ("Everest", 20, "Floor 3", "Projector, microphones, stage"),
]


def next_workday(start: date) -> date:
    while start.weekday() >= 5:
        start += timedelta(days=1)
    return start


def seed_if_empty(session: Session) -> None:
    if session.scalar(select(func.count(User.id))):
        return
    session.add_all(User(name=n, email=e, role=r) for n, e, r in USERS)
    session.add_all(Room(name=n, capacity=c, floor=f, amenities=a) for n, c, f, a in ROOMS)
    session.flush()
    day = date.today()
    session.add_all([
        Booking(room_id=2, user_id=1, day=day, start=time(9, 0), end=time(10, 30), purpose="Sprint planning"),
        Booking(room_id=2, user_id=2, day=day, start=time(13, 0), end=time(14, 0), purpose="Customer call"),
        Booking(room_id=3, user_id=3, day=day, start=time(10, 0), end=time(12, 0), purpose="Quarterly review"),
        Booking(room_id=1, user_id=2, day=day + timedelta(days=1), start=time(11, 0), end=time(11, 30),
                purpose="1:1 catch-up"),
    ])
