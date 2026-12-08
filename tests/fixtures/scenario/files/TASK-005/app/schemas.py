"""Request and response bodies."""

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Format = Literal["csv", "xlsx", "json"]
Urgency = Literal["low", "normal", "high"]


class RequestFields(BaseModel):
    """Fields a requester supplies. All optional here; completeness is checked
    by the validation service so that missing fields can be explained."""

    title: str | None = Field(default=None, max_length=200)
    business_purpose: str | None = Field(default=None, max_length=5000)
    data_subject: str | None = Field(default=None, max_length=300)
    category: str | None = Field(default=None, max_length=60)
    geography: str | None = Field(default=None, max_length=200)
    date_range_start: date | None = None
    date_range_end: date | None = None
    granularity: str | None = Field(default=None, max_length=60)
    urgency: Urgency | None = None
    requested_format: Format | None = None


class DecisionIn(BaseModel):
    decision: Literal["approve", "reject"]
    reason: str = Field(min_length=1, max_length=4000)


class DecisionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    decision: str
    reason: str
    decided_by: str
    decided_at: datetime


class MissingField(BaseModel):
    field: str
    explanation: str


class RequestOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    reference: str
    requester: str
    title: str | None
    business_purpose: str | None
    data_subject: str | None
    category: str | None
    geography: str | None
    date_range_start: date | None
    date_range_end: date | None
    granularity: str | None
    urgency: str
    requested_format: str | None
    status: str
    assigned_owner: str | None
    assigned_queue: str | None
    created_at: datetime
    updated_at: datetime
    decisions: list[DecisionOut] = []
    missing_fields: list[MissingField] = []
