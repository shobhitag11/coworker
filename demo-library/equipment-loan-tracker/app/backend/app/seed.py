"""Demo data, created once on an empty database. Dates are relative to today."""

from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Equipment, Loan, User

USERS = [
    ("Priya Nair", "priya.nair@example.com", "staff"),
    ("Tom Becker", "tom.becker@example.com", "staff"),
    ("Aisha Khan", "aisha.khan@example.com", "staff"),
    ("Marcus Lee", "marcus.lee@example.com", "manager"),
    ("Elena Rossi", "elena.rossi@example.com", "manager"),
]

EQUIPMENT = [
    ("Oscilloscope Tektronix TBS2000", "Test & measurement", "EQ-1001", "200 MHz, 4 channel"),
    ("Digital Multimeter Fluke 87V", "Test & measurement", "EQ-1002", "True-RMS, CAT III"),
    ("Logic Analyzer Saleae Pro 16", "Test & measurement", "EQ-1003", "16 channels, 500 MS/s"),
    ("Thermal Camera FLIR C5", "Inspection", "EQ-1004", "160x120 IR resolution"),
    ("Borescope Teslong 5mm", "Inspection", "EQ-1005", "Waterproof, 5 m cable"),
    ("Laptop Dell Precision 5570", "Computing", "EQ-1006", "32 GB RAM, RTX A1000"),
    ("Raspberry Pi 5 Dev Kit", "Computing", "EQ-1007", "8 GB, case and PSU included"),
    ("3D Printer Prusa MK4", "Fabrication", "EQ-1008", "Build volume 250x210x220 mm"),
    ("Soldering Station Hakko FX-951", "Fabrication", "EQ-1009", "75 W, digital control"),
    ("Total Station Leica TS07", "Surveying", "EQ-1010", "5 arc-second accuracy"),
    ("Drone DJI Mavic 3 Enterprise", "Surveying", "EQ-1011", "Mechanical shutter, 45 min flight"),
    ("Torque Wrench Set", "Hand tools", "EQ-1012", "1/4, 3/8 and 1/2 inch drives"),
]


def seed_if_empty(session: Session) -> None:
    if session.scalar(select(func.count(User.id))):
        return
    session.add_all(User(name=n, email=e, role=r) for n, e, r in USERS)
    session.add_all(Equipment(name=n, category=c, asset_tag=t, description=d) for n, c, t, d in EQUIPMENT)
    session.flush()
    today = date.today()

    def loan(eq: int, who: int, start: int, end: int, status: str, purpose: str, **extra) -> Loan:
        return Loan(equipment_id=eq, borrower_id=who, start_date=today + timedelta(days=start),
                    end_date=today + timedelta(days=end), status=status, purpose=purpose, **extra)

    session.add_all([
        loan(1, 1, -12, -5, "approved", "Bench debugging of motor controller", decided_by_id=4,
             decision_note="Approved"),                                                     # overdue 5 days
        loan(4, 2, -9, -2, "approved", "Thermal survey of switchgear room", decided_by_id=5,
             decision_note="Approved"),                                                     # overdue 2 days
        loan(8, 3, -3, 4, "approved", "Prototype enclosure for sensor node", decided_by_id=4,
             decision_note="Approved"),                                                     # on loan
        loan(6, 1, 1, 6, "pending", "Run simulation for the rail project"),
        loan(11, 2, 3, 5, "pending", "Site survey, north yard"),
        loan(2, 3, -20, -15, "returned", "Wiring check", decided_by_id=4, decision_note="Approved",
             returned_on=today + timedelta(days=-15)),
    ])
