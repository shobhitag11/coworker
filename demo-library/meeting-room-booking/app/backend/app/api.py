"""HTTP API for the meeting room booking system. Routes live under /api."""

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import current_user_id, get_db
from app.models import Booking, Room, User

router = APIRouter()
OPEN_AT, CLOSE_AT, STEP_MINUTES = time(8, 0), time(18, 0), 30


def _user(db: Session = Depends(get_db), user_id: int = Depends(current_user_id)) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(401, "Unknown user")
    return user


def _admin(user: User = Depends(_user)) -> User:
    if user.role != "admin":
        raise HTTPException(403, "Only administrators can manage rooms")
    return user


def _slot_label(value: time) -> str:
    return value.strftime("%H:%M")


def _booking_out(item: Booking) -> dict:
    return {"id": item.id, "room": {"id": item.room.id, "name": item.room.name, "capacity": item.room.capacity},
            "booked_by": {"id": item.user.id, "name": item.user.name}, "day": item.day,
            "start": _slot_label(item.start), "end": _slot_label(item.end), "purpose": item.purpose,
            "status": item.status}


def _room_out(room: Room) -> dict:
    return {"id": room.id, "name": room.name, "capacity": room.capacity, "floor": room.floor,
            "amenities": room.amenities, "active": room.active}


def _overlapping(db: Session, room_id: int, day: date, start: time, end: time) -> Booking | None:
    return db.scalars(select(Booking).where(
        Booking.room_id == room_id, Booking.day == day, Booking.status == "confirmed",
        Booking.start < end, Booking.end > start)).first()


@router.get("/users", tags=["people"])
def list_users(db: Session = Depends(get_db)) -> list[dict]:
    return [{"id": u.id, "name": u.name, "email": u.email, "role": u.role} for u in db.scalars(select(User))]


@router.get("/rooms", tags=["rooms"])
def list_rooms(include_inactive: bool = False, db: Session = Depends(get_db)) -> list[dict]:
    query = select(Room).order_by(Room.capacity, Room.name)
    if not include_inactive:
        query = query.where(Room.active.is_(True))
    return [_room_out(r) for r in db.scalars(query)]


def _free_slots(bookings: list[Booking]) -> list[str]:
    """Start times (HH:MM) of every free 30-minute slot between opening and closing."""
    slots, cursor = [], datetime.combine(date.today(), OPEN_AT)
    close = datetime.combine(date.today(), CLOSE_AT)
    while cursor < close:
        slot_end = cursor + timedelta(minutes=STEP_MINUTES)
        if not any(b.start < slot_end.time() and b.end > cursor.time() for b in bookings):
            slots.append(_slot_label(cursor.time()))
        cursor = slot_end
    return slots


@router.get("/availability", tags=["rooms"])
def availability(day: date, min_capacity: int = 0, db: Session = Depends(get_db)) -> dict:
    """Every active room with its bookings and free slots for one day."""
    rooms = [r for r in db.scalars(select(Room).where(Room.active.is_(True)).order_by(Room.capacity, Room.name))
             if r.capacity >= min_capacity]
    result = []
    for room in rooms:
        bookings = list(db.scalars(select(Booking).where(
            Booking.room_id == room.id, Booking.day == day, Booking.status == "confirmed").order_by(Booking.start)))
        result.append({**_room_out(room), "bookings": [_booking_out(b) for b in bookings],
                       "free_slots": _free_slots(bookings)})
    return {"day": day, "opens": _slot_label(OPEN_AT), "closes": _slot_label(CLOSE_AT),
            "step_minutes": STEP_MINUTES, "rooms": result}


class NewBooking(BaseModel):
    room_id: int
    day: date
    start: time
    end: time
    purpose: str = Field(min_length=3, max_length=300)


@router.post("/bookings", status_code=201, tags=["bookings"])
def book(body: NewBooking, db: Session = Depends(get_db), user: User = Depends(_user)) -> dict:
    room = db.get(Room, body.room_id)
    if room is None or not room.active:
        raise HTTPException(404, "Room not found or not available for booking")
    if body.end <= body.start:
        raise HTTPException(422, "The end time must be after the start time")
    if body.start < OPEN_AT or body.end > CLOSE_AT:
        raise HTTPException(422, f"Rooms can be booked between {_slot_label(OPEN_AT)} and {_slot_label(CLOSE_AT)}")
    if body.start.minute % STEP_MINUTES or body.end.minute % STEP_MINUTES:
        raise HTTPException(422, f"Bookings start and end on {STEP_MINUTES}-minute boundaries")
    if datetime.combine(body.day, body.start) < datetime.now():
        raise HTTPException(422, "That time has already passed")
    clash = _overlapping(db, room.id, body.day, body.start, body.end)
    if clash:
        raise HTTPException(409, f"{room.name} is already booked {_slot_label(clash.start)}-{_slot_label(clash.end)} "
                                 f"by {clash.user.name}")
    item = Booking(room_id=room.id, user_id=user.id, day=body.day, start=body.start, end=body.end,
                   purpose=body.purpose.strip())
    db.add(item)
    db.flush()
    db.refresh(item)
    return _booking_out(item)


@router.get("/bookings", tags=["bookings"])
def my_bookings(include_past: bool = False, db: Session = Depends(get_db), user: User = Depends(_user)) -> list[dict]:
    query = select(Booking).where(Booking.user_id == user.id).order_by(Booking.day, Booking.start)
    if not include_past:
        query = query.where(Booking.day >= date.today())
    return [_booking_out(b) for b in db.scalars(query)]


@router.delete("/bookings/{booking_id}", tags=["bookings"])
def cancel(booking_id: int, db: Session = Depends(get_db), user: User = Depends(_user)) -> dict:
    item = db.get(Booking, booking_id)
    if item is None:
        raise HTTPException(404, "Booking not found")
    if item.user_id != user.id and user.role != "admin":
        raise HTTPException(403, "You can only cancel your own bookings")
    if item.status == "cancelled":
        raise HTTPException(409, "This booking is already cancelled")
    item.status = "cancelled"
    db.flush()
    return _booking_out(item)


class RoomBody(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    capacity: int = Field(ge=1, le=500)
    floor: str = Field(default="", max_length=20)
    amenities: str = Field(default="", max_length=200)


@router.post("/rooms", status_code=201, tags=["rooms"])
def create_room(body: RoomBody, db: Session = Depends(get_db), _: User = Depends(_admin)) -> dict:
    if db.scalars(select(Room).where(Room.name == body.name.strip())).first():
        raise HTTPException(409, "A room with that name already exists")
    room = Room(name=body.name.strip(), capacity=body.capacity, floor=body.floor, amenities=body.amenities)
    db.add(room)
    db.flush()
    return _room_out(room)


@router.put("/rooms/{room_id}", tags=["rooms"])
def update_room(room_id: int, body: RoomBody, db: Session = Depends(get_db), _: User = Depends(_admin)) -> dict:
    room = db.get(Room, room_id)
    if room is None:
        raise HTTPException(404, "Room not found")
    taken = db.scalars(select(Room).where(Room.name == body.name.strip(), Room.id != room_id)).first()
    if taken:
        raise HTTPException(409, "A room with that name already exists")
    room.name, room.capacity, room.floor, room.amenities = body.name.strip(), body.capacity, body.floor, body.amenities
    db.flush()
    return _room_out(room)


class ActiveBody(BaseModel):
    active: bool
    cancel_future_bookings: bool = False


@router.post("/rooms/{room_id}/active", tags=["rooms"])
def set_active(room_id: int, body: ActiveBody, db: Session = Depends(get_db), _: User = Depends(_admin)) -> dict:
    room = db.get(Room, room_id)
    if room is None:
        raise HTTPException(404, "Room not found")
    if not body.active:
        future = list(db.scalars(select(Booking).where(Booking.room_id == room_id, Booking.status == "confirmed",
                                                       Booking.day >= date.today())))
        if future and not body.cancel_future_bookings:
            raise HTTPException(409, f"{len(future)} upcoming booking(s) exist. Cancel them too to retire this room.")
        for item in future:
            item.status = "cancelled"
    room.active = body.active
    db.flush()
    return _room_out(room)
