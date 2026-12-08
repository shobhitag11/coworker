"""Demo data, created once on an empty database. Timestamps are relative to now."""

from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Complaint, Note, User

USERS = [
    ("Hannah Cole", "hannah.cole@example.com", "agent", None),
    ("Ravi Patel", "ravi.patel@example.com", "agent", None),
    ("Sofia Alvarez", "sofia.alvarez@example.com", "team", "Billing"),
    ("James O'Neil", "james.oneil@example.com", "team", "Network Outage"),
    ("Mei Chen", "mei.chen@example.com", "team", "Water Quality"),
    ("Daniel Okoye", "daniel.okoye@example.com", "team", "Metering"),
    ("Grace Whitfield", "grace.whitfield@example.com", "supervisor", None),
]

SEED = [  # (customer, category, severity, status, age in hours, description)
    ("Linda Barrett", "Billing", "medium", "open", 150, "Charged twice for October. Two direct debits of 84.20 left the account."),
    ("Omar Haddad", "Network Outage", "critical", "in_progress", 30, "No supply since Tuesday evening in the whole of Elm Street."),
    ("Chloe Martin", "Water Quality", "high", "open", 76, "Tap water is brown and has a strong chlorine smell."),
    ("Peter Novak", "Metering", "low", "open", 8, "Meter display is faded and hard to read."),
    ("Yuki Tanaka", "Billing", "high", "in_progress", 52, "Estimated bill is three times the usual amount."),
    ("Ben Fischer", "Network Outage", "medium", "resolved", 100, "Repeated short power cuts in the evening."),
    ("Amara Obi", "Metering", "medium", "open", 28, "Smart meter shows zero usage for two weeks."),
]


def seed_if_empty(session: Session) -> None:
    if session.scalar(select(func.count(User.id))):
        return
    session.add_all(User(name=n, email=e, role=r, team=t) for n, e, r, t in USERS)
    session.flush()
    teams = {"Billing": 3, "Network Outage": 4, "Water Quality": 5, "Metering": 6}
    now = datetime.utcnow()
    for number, (customer, category, severity, status, age, text) in enumerate(SEED, start=1):
        created = now - timedelta(hours=age)
        complaint = Complaint(
            reference=f"CMP-{number:04d}", customer_name=customer, contact=f"{customer.split()[0].lower()}@mail.example",
            account_number=f"AC-{70000 + number * 37}", category=category, severity=severity, description=text,
            status=status, team=category, logged_by_id=1 + number % 2, created_at=created, updated_at=created)
        session.add(complaint)
        session.flush()
        if status != "open":
            session.add(Note(complaint_id=complaint.id, author_id=teams[category], status="in_progress",
                             text="Picked up by the team and investigating.", created_at=created + timedelta(hours=2)))
        if status == "resolved":
            session.add(Note(complaint_id=complaint.id, author_id=teams[category], status="resolved",
                             text="Fault on the feeder repaired; supply stable for 24 hours.",
                             created_at=created + timedelta(hours=60)))
