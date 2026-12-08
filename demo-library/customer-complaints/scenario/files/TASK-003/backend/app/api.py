"""HTTP API for the complaint management app. Routes live under /api."""

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db import current_user_id, get_db
from app.models import Complaint, Note, User

router = APIRouter()

CATEGORY_TEAMS = {  # each category is routed to exactly one resolution team
    "Billing": "Billing",
    "Network Outage": "Network Outage",
    "Water Quality": "Water Quality",
    "Metering": "Metering",
}
SEVERITIES = ("low", "medium", "high", "critical")
OPEN_STATUSES = ("open", "in_progress")
TRANSITIONS = {  # status -> allowed next statuses
    "open": {"in_progress", "resolved"},
    "in_progress": {"resolved"},
    "resolved": {"in_progress", "closed"},
    "closed": set(),
}
AGE_BUCKETS = (("Under 1 day", 0, 24), ("1 to 3 days", 24, 72), ("3 to 7 days", 72, 168), ("Over 7 days", 168, None))


def _user(db: Session = Depends(get_db), user_id: int = Depends(current_user_id)) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(401, "Unknown user")
    return user


def _age_hours(item: Complaint) -> float:
    return round((datetime.utcnow() - item.created_at).total_seconds() / 3600, 1)


def _out(item: Complaint, notes: bool = False) -> dict:
    data = {
        "id": item.id, "reference": item.reference, "customer_name": item.customer_name, "contact": item.contact,
        "account_number": item.account_number, "category": item.category, "severity": item.severity,
        "description": item.description, "status": item.status, "team": item.team,
        "logged_by": item.logged_by.name, "created_at": item.created_at, "updated_at": item.updated_at,
        "age_hours": _age_hours(item),
    }
    if notes:
        data["notes"] = [{"id": n.id, "author": n.author.name, "status": n.status, "text": n.text,
                          "created_at": n.created_at} for n in item.notes]
    return data


@router.get("/users", tags=["people"])
def list_users(db: Session = Depends(get_db)) -> list[dict]:
    return [{"id": u.id, "name": u.name, "email": u.email, "role": u.role, "team": u.team}
            for u in db.scalars(select(User).order_by(User.id))]


@router.get("/config", tags=["reference"])
def config() -> dict:
    return {"categories": list(CATEGORY_TEAMS), "severities": list(SEVERITIES), "teams": sorted(set(CATEGORY_TEAMS.values())),
            "team_for_category": CATEGORY_TEAMS, "statuses": list(TRANSITIONS)}


class NewComplaint(BaseModel):
    customer_name: str = Field(min_length=2, max_length=120)
    contact: str = Field(min_length=3, max_length=120)
    account_number: str = Field(default="", max_length=30)
    category: str
    severity: Literal["low", "medium", "high", "critical"]
    description: str = Field(min_length=10, max_length=2000)


@router.post("/complaints", status_code=201, tags=["complaints"])
def log_complaint(body: NewComplaint, db: Session = Depends(get_db), user: User = Depends(_user)) -> dict:
    if user.role not in ("agent", "supervisor"):
        raise HTTPException(403, "Only support agents can log complaints")
    if body.category not in CATEGORY_TEAMS:
        raise HTTPException(422, f"Unknown category. Choose one of: {', '.join(CATEGORY_TEAMS)}")
    now = datetime.utcnow()
    count = db.scalar(select(func.count(Complaint.id))) or 0
    item = Complaint(reference=f"CMP-{count + 1:04d}", customer_name=body.customer_name.strip(),
                     contact=body.contact.strip(), account_number=body.account_number.strip(),
                     category=body.category, severity=body.severity, description=body.description.strip(),
                     team=CATEGORY_TEAMS[body.category], logged_by_id=user.id, created_at=now, updated_at=now)
    db.add(item)
    db.flush()
    db.refresh(item)
    return _out(item, notes=True)


def _visible(user: User, item: Complaint) -> bool:
    return user.role != "team" or item.team == user.team


@router.get("/complaints", tags=["complaints"])
def list_complaints(status: str = "", team: str = "", category: str = "", severity: str = "", q: str = "",
                    db: Session = Depends(get_db), user: User = Depends(_user)) -> list[dict]:
    query = select(Complaint).order_by(Complaint.created_at.desc())
    if user.role == "team":
        query = query.where(Complaint.team == user.team)  # a team only sees its own queue
    elif team:
        query = query.where(Complaint.team == team)
    if status == "active":
        query = query.where(Complaint.status.in_(OPEN_STATUSES))
    elif status:
        query = query.where(Complaint.status == status)
    if category:
        query = query.where(Complaint.category == category)
    if severity:
        query = query.where(Complaint.severity == severity)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(Complaint.customer_name.ilike(like) | Complaint.reference.ilike(like)
                            | Complaint.description.ilike(like))
    return [_out(x) for x in db.scalars(query)]


@router.get("/complaints/{complaint_id}", tags=["complaints"])
def get_complaint(complaint_id: int, db: Session = Depends(get_db), user: User = Depends(_user)) -> dict:
    item = db.get(Complaint, complaint_id)
    if item is None or not _visible(user, item):
        raise HTTPException(404, "Complaint not found")
    return _out(item, notes=True)


class Update(BaseModel):
    status: Literal["in_progress", "resolved", "closed"]
    note: str = Field(min_length=3, max_length=1000)


@router.post("/complaints/{complaint_id}/updates", tags=["complaints"])
def update_complaint(complaint_id: int, body: Update, db: Session = Depends(get_db),
                     user: User = Depends(_user)) -> dict:
    item = db.get(Complaint, complaint_id)
    if item is None or not _visible(user, item):
        raise HTTPException(404, "Complaint not found")
    if user.role == "agent":
        raise HTTPException(403, "Only the resolution team or a supervisor can update a complaint")
    if body.status == "closed" and user.role != "supervisor":
        raise HTTPException(403, "Only a supervisor can close a complaint")
    if body.status not in TRANSITIONS[item.status]:
        raise HTTPException(409, f"A {item.status.replace('_', ' ')} complaint cannot move to "
                                 f"{body.status.replace('_', ' ')}")
    now = datetime.utcnow()
    item.status = body.status
    item.updated_at = now
    db.add(Note(complaint_id=item.id, author_id=user.id, status=body.status, text=body.note.strip(), created_at=now))
    db.flush()
    db.refresh(item)
    return _out(item, notes=True)


@router.get("/supervisor/open", tags=["supervisor"])
def open_by_age(db: Session = Depends(get_db), user: User = Depends(_user)) -> dict:
    if user.role != "supervisor":
        raise HTTPException(403, "Supervisors only")
    items = sorted(db.scalars(select(Complaint).where(Complaint.status.in_(OPEN_STATUSES))),
                   key=lambda x: x.created_at)  # oldest first
    rows = [_out(x) for x in items]
    buckets = []
    for label, low, high in AGE_BUCKETS:
        count = sum(1 for r in rows if r["age_hours"] >= low and (high is None or r["age_hours"] < high))
        buckets.append({"label": label, "count": count})
    by_team: dict[str, int] = {}
    for row in rows:
        by_team[row["team"]] = by_team.get(row["team"], 0) + 1
    return {"total": len(rows), "buckets": buckets, "by_team": by_team, "complaints": rows}

