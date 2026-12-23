import os
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


def demo():
    return os.getenv("APP_MODE", "demo") != "lab"


class Guest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    first_name: str = Field(min_length=1, max_length=80)
    last_name: str = Field(min_length=1, max_length=80)
    email: str = Field(pattern=r"^[^@ ]+@[^@ ]+\.[^@ ]+$", max_length=200)
    phone: str = Field(pattern=r"^[+0-9 ()-]{5,25}$")


TicketPriority = Literal["P1", "P2", "P3", "P4"]
TicketStatus = Literal[
    "NEW", "IN_PROGRESS", "WAITING_ON_CUSTOMER", "ESCALATED", "RESOLVED", "CLOSED"
]


class TicketIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5)
    reporter: str = Field(min_length=1, max_length=120)
    category: str = Field(min_length=1, max_length=60)
    priority: TicketPriority = "P3"
    owner: str = Field(default="Unassigned", max_length=80)
    reservation_id: int | None = Field(default=None, gt=0)


class TicketPatch(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=5)
    category: str | None = Field(default=None, min_length=1, max_length=60)
    owner: str | None = Field(default=None, max_length=80)
    priority: TicketPriority | None = None
    status: TicketStatus | None = None
    root_cause: str | None = None
    resolution: str | None = None


class TicketNoteIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    author: str = Field(min_length=1, max_length=120)
    note: str = Field(min_length=1)
    event_type: str = Field(default="note", max_length=40)
