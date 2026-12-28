from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ResponseInput(Request):
    event_id: UUID
    expected_stage: str | None = None
    demo_version: UUID | None = None
    mode: Literal["offline", "live"] = "offline"
    text: str = Field(max_length=1000, pattern=r"^[^\x00]*$")


class Reset(Request):
    confirmation: Literal["RESET DEMO"]


class Health(BaseModel):
    postgres: bool
    mongodb: bool
    groq_configured: bool
    tracing_enabled: bool


class Customer(BaseModel):
    id: str
    name: str
    address: str
    do_not_call: bool


class Visit(BaseModel):
    id: str
    customer_id: str
    name: str
    appliance: str
    service_date: date
    slot: str | None
    technician_id: str | None
    status: str
    stage: str
    reason: str | None
    review_required: bool
    do_not_call: bool
    rescheduled: bool


class Stats(BaseModel):
    service_date: date
    total: int
    confirmed: int
    cancelled: int
    reserved: int
    rescheduled: int
    technicians: int
    waiting: int
    available: int
    handoffs: int


class Window(BaseModel):
    issue: str | None = None
    technician_id: str
    technician: str
    skills: list[str]
    slot: str
    status: str
    visit_id: str | None
    customer: str | None
    appliance: str | None


class Waiting(BaseModel):
    customer_id: str
    name: str
    appliance: str
    priority: int
    preferred_slot: str
    eligible: bool
    status: str
    promoted_visit_id: str | None
    reason: str | None


class Start(BaseModel):
    visit_id: str
    stage: str
    reply: str
    demo_version: UUID | None = None


class Result(Start):
    action: str
    reason: str
    event_id: UUID
    details: dict
    source_id: str | None = None
    promotion: dict | None = None
    pending: bool


class Log(BaseModel):
    route: list[str] = []
    trace_id: UUID | None = None
    visit_id: str
    event_id: UUID
    received_at: datetime
    text: str
    normalized_text: str | None = None
    reply: str
    details: dict | None
    action: str
    reason: str
    stage: str
    source_id: str | None
    promotion: dict | None
    handoff: bool
    pending: bool


class Evidence(BaseModel):
    id: str
    topic: str
    quote: str
