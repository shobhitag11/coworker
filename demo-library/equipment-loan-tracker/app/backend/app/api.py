"""HTTP API for the equipment loan tracker. Routes live under /api."""

from datetime import date, timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.db import current_user_id, get_db
from app.models import Equipment, Loan, User

router = APIRouter()
ACTIVE = ("pending", "approved")


def _user(db: Session, user_id: int) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(401, "Unknown user")
    return user


def _manager(db: Session = Depends(get_db), user_id: int = Depends(current_user_id)) -> User:
    user = _user(db, user_id)
    if user.role != "manager":
        raise HTTPException(403, "Only managers can do this")
    return user


def _member(db: Session = Depends(get_db), user_id: int = Depends(current_user_id)) -> User:
    return _user(db, user_id)


def _loan_out(loan: Loan, today: date) -> dict:
    overdue = loan.status == "approved" and loan.end_date < today
    return {
        "id": loan.id,
        "equipment": {"id": loan.equipment.id, "name": loan.equipment.name, "asset_tag": loan.equipment.asset_tag,
                      "category": loan.equipment.category},
        "borrower": {"id": loan.borrower.id, "name": loan.borrower.name, "email": loan.borrower.email},
        "start_date": loan.start_date, "end_date": loan.end_date, "purpose": loan.purpose,
        "status": loan.status, "decision_note": loan.decision_note,
        "decided_by": loan.decided_by.name if loan.decided_by else None,
        "returned_on": loan.returned_on,
        "overdue": overdue, "days_overdue": (today - loan.end_date).days if overdue else 0,
    }


def _conflict(db: Session, equipment_id: int, start: date, end: date, ignore: int | None = None) -> Loan | None:
    """An approved loan of the same item whose dates overlap [start, end]."""
    query = select(Loan).where(Loan.equipment_id == equipment_id, Loan.status == "approved",
                               Loan.start_date <= end, Loan.end_date >= start)
    if ignore is not None:
        query = query.where(Loan.id != ignore)
    return db.scalars(query).first()


@router.get("/users", tags=["people"])
def list_users(db: Session = Depends(get_db)) -> list[dict]:
    return [{"id": u.id, "name": u.name, "email": u.email, "role": u.role}
            for u in db.scalars(select(User).order_by(User.role.desc(), User.name))]


@router.get("/me", tags=["people"])
def me(user: User = Depends(_member)) -> dict:
    return {"id": user.id, "name": user.name, "email": user.email, "role": user.role}


@router.get("/equipment", tags=["equipment"])
def list_equipment(q: str = "", category: str = "", available_from: date | None = None,
                   available_to: date | None = None, db: Session = Depends(get_db)) -> list[dict]:
    today = date.today()
    query = select(Equipment).where(Equipment.retired.is_(False)).order_by(Equipment.category, Equipment.name)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(or_(Equipment.name.ilike(like), Equipment.asset_tag.ilike(like),
                                Equipment.description.ilike(like)))
    if category:
        query = query.where(Equipment.category == category)
    rows = []
    for item in db.scalars(query):
        loans = list(db.scalars(select(Loan).where(Loan.equipment_id == item.id, Loan.status.in_(ACTIVE))
                                .order_by(Loan.start_date)))
        current = next((x for x in loans if x.status == "approved" and x.start_date <= today
                        and (x.end_date >= today or x.returned_on is None)), None)
        status = "available"
        if current:
            status = "overdue" if current.end_date < today else "on_loan"
        free_from = max((x.end_date for x in loans if x.status == "approved"), default=None)
        if available_from and available_to and _conflict(db, item.id, available_from, available_to):
            continue
        rows.append({
            "id": item.id, "name": item.name, "category": item.category, "asset_tag": item.asset_tag,
            "description": item.description, "status": status,
            "on_loan_until": current.end_date if current else None,
            "booked_until": free_from,
        })
    return rows


@router.get("/equipment/categories", tags=["equipment"])
def categories(db: Session = Depends(get_db)) -> list[str]:
    return sorted(set(db.scalars(select(Equipment.category).where(Equipment.retired.is_(False)))))


class LoanRequest(BaseModel):
    equipment_id: int
    start_date: date
    end_date: date
    purpose: str = Field(min_length=3, max_length=500)


@router.post("/loans", status_code=201, tags=["loans"])
def request_loan(body: LoanRequest, db: Session = Depends(get_db), user: User = Depends(_member)) -> dict:
    today = date.today()
    item = db.get(Equipment, body.equipment_id)
    if item is None or item.retired:
        raise HTTPException(404, "Equipment not found")
    if body.start_date < today:
        raise HTTPException(422, "The loan cannot start in the past")
    if body.end_date < body.start_date:
        raise HTTPException(422, "The return date must be on or after the start date")
    if (body.end_date - body.start_date).days > 60:
        raise HTTPException(422, "Loans are limited to 60 days")
    clash = _conflict(db, item.id, body.start_date, body.end_date)
    if clash:
        raise HTTPException(409, f"{item.name} is already on loan {clash.start_date} to {clash.end_date}")
    loan = Loan(equipment_id=item.id, borrower_id=user.id, start_date=body.start_date, end_date=body.end_date,
                purpose=body.purpose.strip(), status="pending")
    db.add(loan)
    db.flush()
    db.refresh(loan)
    return _loan_out(loan, today)


@router.get("/loans", tags=["loans"])
def list_loans(scope: Literal["mine", "all"] = "mine", status: str = "", db: Session = Depends(get_db),
               user: User = Depends(_member)) -> list[dict]:
    query = select(Loan).order_by(Loan.start_date.desc(), Loan.id.desc())
    if scope == "all":
        if user.role != "manager":
            raise HTTPException(403, "Only managers can see everyone's loans")
    else:
        query = query.where(Loan.borrower_id == user.id)
    if status:
        query = query.where(Loan.status == status)
    today = date.today()
    return [_loan_out(x, today) for x in db.scalars(query)]


class Decision(BaseModel):
    approve: bool
    note: str = Field(default="", max_length=500)


@router.post("/loans/{loan_id}/decision", tags=["loans"])
def decide(loan_id: int, body: Decision, db: Session = Depends(get_db), manager: User = Depends(_manager)) -> dict:
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise HTTPException(404, "Loan not found")
    if loan.status != "pending":
        raise HTTPException(409, f"This request was already {loan.status}")
    if body.approve:
        clash = _conflict(db, loan.equipment_id, loan.start_date, loan.end_date, ignore=loan.id)
        if clash:
            raise HTTPException(409, f"Cannot approve: overlaps an approved loan ({clash.start_date} to {clash.end_date})")
    elif not body.note.strip():
        raise HTTPException(422, "Give a reason when rejecting a request")
    loan.status = "approved" if body.approve else "rejected"
    loan.decided_by_id = manager.id
    loan.decision_note = body.note.strip()
    db.flush()
    db.refresh(loan)
    return _loan_out(loan, date.today())


@router.post("/loans/{loan_id}/return", tags=["loans"])
def mark_returned(loan_id: int, db: Session = Depends(get_db), _: User = Depends(_manager)) -> dict:
    loan = db.get(Loan, loan_id)
    if loan is None:
        raise HTTPException(404, "Loan not found")
    if loan.status != "approved":
        raise HTTPException(409, "Only approved loans can be returned")
    loan.status = "returned"
    loan.returned_on = date.today()
    db.flush()
    db.refresh(loan)
    return _loan_out(loan, date.today())


@router.get("/dashboard", tags=["dashboard"])
def dashboard(db: Session = Depends(get_db), _: User = Depends(_manager)) -> dict:
    today = date.today()
    soon = today + timedelta(days=3)
    loans = list(db.scalars(select(Loan).where(Loan.status.in_(("approved", "pending")))))
    overdue = sorted((x for x in loans if x.status == "approved" and x.end_date < today),
                     key=lambda x: x.end_date)
    due_soon = [x for x in loans if x.status == "approved" and today <= x.end_date <= soon]
    on_loan = [x for x in loans if x.status == "approved" and x.start_date <= today]
    return {
        "overdue": [_loan_out(x, today) for x in overdue],
        "due_soon": [_loan_out(x, today) for x in due_soon],
        "counts": {"overdue": len(overdue), "on_loan": len(on_loan), "due_soon": len(due_soon),
                   "pending": sum(1 for x in loans if x.status == "pending")},
    }

