"""ORM models for data requests, routing rules, decisions and audit records."""

from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class RequestStatus:
    """Request lifecycle states for the first increment (WF-001)."""

    CLARIFICATION_REQUIRED = "CLARIFICATION_REQUIRED"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    ADMIN_QUEUE = "ADMIN_QUEUE"
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"


class DataRequest(Base):
    __tablename__ = "data_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    reference: Mapped[str | None] = mapped_column(String(20), unique=True, index=True)
    requester: Mapped[str] = mapped_column(String(320), nullable=False)
    title: Mapped[str | None] = mapped_column(String(200))
    business_purpose: Mapped[str | None] = mapped_column(Text)
    data_subject: Mapped[str | None] = mapped_column(String(300))
    category: Mapped[str | None] = mapped_column(String(60))
    geography: Mapped[str | None] = mapped_column(String(200))
    date_range_start: Mapped[date | None] = mapped_column(Date)
    date_range_end: Mapped[date | None] = mapped_column(Date)
    granularity: Mapped[str | None] = mapped_column(String(60))
    urgency: Mapped[str] = mapped_column(String(20), default="normal", nullable=False)
    requested_format: Mapped[str | None] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(40), nullable=False)
    assigned_owner: Mapped[str | None] = mapped_column(String(320))
    assigned_queue: Mapped[str | None] = mapped_column(String(120))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow,
                                                 nullable=False)

    decisions: Mapped[list["Decision"]] = relationship(back_populates="request", order_by="Decision.decided_at")
    audit_records: Mapped[list["AuditRecord"]] = relationship(back_populates="request",
                                                              order_by="AuditRecord.created_at")


class RoutingRule(Base):
    __tablename__ = "routing_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(60), unique=True, nullable=False)
    owner: Mapped[str] = mapped_column(String(320), nullable=False)
    queue: Mapped[str] = mapped_column(String(120), nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Decision(Base):
    __tablename__ = "decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("data_requests.id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(20), nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    decided_by: Mapped[str] = mapped_column(String(320), nullable=False)
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    request: Mapped[DataRequest] = relationship(back_populates="decisions")


class AuditRecord(Base):
    __tablename__ = "audit_records"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("data_requests.id"), nullable=False)
    actor: Mapped[str] = mapped_column(String(320), nullable=False)
    action: Mapped[str] = mapped_column(String(60), nullable=False)
    from_status: Mapped[str | None] = mapped_column(String(40))
    to_status: Mapped[str | None] = mapped_column(String(40))
    details: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    request: Mapped[DataRequest] = relationship(back_populates="audit_records")
