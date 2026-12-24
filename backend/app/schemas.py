from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class CustomerOut(ORM):
    id: int
    name: str
    email: str
    plan: str
    tenure_months: int
    monthly_spend: float
    tickets_last_90d: int


class OrderOut(ORM):
    id: int
    customer_id: int
    item: str
    total: float
    status: str
    tracking_number: str | None
    refunded_amount: float
    created_at: datetime


class TicketCreate(BaseModel):
    customer_email: EmailStr
    subject: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=10_000)


class ActionOut(ORM):
    id: int
    ticket_id: int
    run_id: int | None
    type: str
    payload: dict[str, Any]
    rationale: str
    status: str
    decided_by: str | None
    decided_at: datetime | None
    result: str | None
    created_at: datetime


class AgentRunOut(ORM):
    id: int
    ticket_id: int
    status: str
    summary: str
    steps: list[dict[str, Any]]
    input_tokens: int
    output_tokens: int
    created_at: datetime


class TicketOut(ORM):
    id: int
    customer_id: int
    subject: str
    body: str
    status: str
    created_at: datetime
    customer: CustomerOut


class TicketDetail(TicketOut):
    actions: list[ActionOut]
    runs: list[AgentRunOut]


class Decision(BaseModel):
    reviewer: str = Field(min_length=1, max_length=120)
    # Reviewers may edit a drafted reply before sending it.
    edited_message: str | None = Field(default=None, max_length=10_000)
    note: str | None = Field(default=None, max_length=1_000)


class ChurnOut(BaseModel):
    customer_id: int
    probability: float
    risk: str
    source: str
