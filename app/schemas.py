from typing import Literal, TypedDict, get_args

from pydantic import BaseModel, ConfigDict, Field

Slot = Literal["09:00-11:00", "11:00-13:00", "14:00-16:00", "16:00-18:00"]
SLOTS = get_args(Slot)


class Details(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    intent: Literal["confirm", "cancel", "reschedule", "unavailable", "opt_out", "question", "unknown"]
    issue: str | None = Field(min_length=1)
    landmark: str | None = Field(min_length=1)
    preferred_slot: Slot | None
    urgent: bool
    unclear: bool
    language: Literal["en", "hi", "mixed"]


class Turn(TypedDict, total=False):
    source_id: str
    visit_id: str
    event_id: str
    text: str
    normalized_text: str
    candidate_slot: str | None
    offered_slots: list[str]
    stage: str
    retries: int
    blocked: bool
    opt_out: bool
    details: dict
    action: str
    reason: str
    reply: str
    promotion: dict
    review: bool
    pending: bool
