"""Strict input contracts and opportunity identity."""
from datetime import date
from enum import StrEnum
import json
import re
import unicodedata
from urllib.parse import urlsplit, urlunsplit
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

class WorkMode(StrEnum):
    onsite = "onsite"
    hybrid = "hybrid"
    remote = "remote"
    unspecified = "unspecified"

class Employment(StrEnum):
    internship = "internship"
    full_time = "full-time"
    part_time = "part-time"
    contract = "contract"
    other = "other"
    unspecified = "unspecified"

class Stage(StrEnum):
    applied = "Applied"
    screening = "Screening"
    assessment = "Assessment"
    interview = "Interview"
    offer = "Offer"
    hired = "Hired"
    rejected = "Rejected"
    withdrawn = "Withdrawn"

def normalize(value: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())

def canonical_url(value: str) -> str:
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in value) or "\\" in value:
        raise ValueError("invalid URL")
    try:
        u = urlsplit(value)
        if u.scheme.lower() not in {"http", "https"} or not u.hostname or u.username is not None or u.password is not None:
            raise ValueError("invalid URL")
        port = u.port
        if port == 0:
            raise ValueError("invalid URL port")
        host = u.hostname.lower()
        if ":" in host:
            host = "[" + host + "]"
        elif not re.fullmatch(r"[a-z0-9.-]+", host, re.ASCII):
            raise ValueError("invalid URL host")
        if port and not (u.scheme == "http" and port == 80 or u.scheme == "https" and port == 443):
            host += f":{port}"
        return urlunsplit((u.scheme.lower(), host, u.path or "/", u.query, ""))
    except ValueError:
        raise ValueError("invalid URL") from None

def identity(o: dict) -> str:
    common = [normalize(o["company"]), normalize(o["title"])]
    parts = ["url", *common, canonical_url(o["source_url"])] if o["source_url"] else [
        "manual", *common, normalize(o["location"]), o["work_mode"]]
    return json.dumps(parts, ensure_ascii=False, separators=(",", ":"))

Short = Annotated[str, Field(min_length=1, max_length=160)]
Location = Annotated[str, Field(max_length=160)]
Notes = Annotated[str, Field(max_length=4000)]
URL = Annotated[str, Field(min_length=1, max_length=2048)]
Positive = Annotated[StrictInt, Field(gt=0, le=2**63-1)]

class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def no_control(cls, v):
        if isinstance(v, str) and any(ord(c) < 32 and c not in "\n\r\t" or ord(c) == 127 for c in v):
            raise ValueError("control character")
        return v

class Opportunity(Input):
    company: Short
    title: Short
    source_url: URL | None = None
    location: Location = ""
    work_mode: WorkMode = WorkMode.unspecified
    employment_type: Employment = Employment.unspecified
    notes: Notes = ""

    @field_validator("company", "title", "location")
    @classmethod
    def single_line(cls, v):
        if any(c in v for c in "\n\r\t"):
            raise ValueError("single line")
        return v

    @field_validator("source_url")
    @classmethod
    def url(cls, v):
        if v is not None:
            canonical_url(v)
        return v

class OpportunityPatch(Input):
    company: Short | None = None
    title: Short | None = None
    source_url: URL | None = None
    location: Location | None = None
    work_mode: WorkMode | None = None
    employment_type: Employment | None = None
    notes: Notes | None = None

class Application(Input):
    opportunity_id: Positive
    applied_date: date
    next_follow_up_date: date | None = None
    notes: Notes = ""

    @field_validator("applied_date", "next_follow_up_date", mode="before")
    @classmethod
    def exact_date(cls, v):
        if v is not None and not (isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)):
            raise ValueError("expected ISO date")
        return v

class ApplicationPatch(Input):
    applied_date: date | None = None
    next_follow_up_date: date | None = None
    notes: Notes | None = None

    @field_validator("applied_date", "next_follow_up_date", mode="before")
    @classmethod
    def exact_date(cls, v):
        return Application.exact_date(v)

# The explicit matrix is the sole transition policy; terminal stages cannot reopen.
TRANSITIONS = {
    Stage.applied: frozenset({Stage.screening, Stage.assessment, Stage.interview, Stage.offer, Stage.rejected, Stage.withdrawn}),
    Stage.screening: frozenset({Stage.assessment, Stage.interview, Stage.offer, Stage.rejected, Stage.withdrawn}),
    Stage.assessment: frozenset({Stage.interview, Stage.offer, Stage.rejected, Stage.withdrawn}),
    Stage.interview: frozenset({Stage.assessment, Stage.offer, Stage.rejected, Stage.withdrawn}),
    Stage.offer: frozenset({Stage.hired, Stage.rejected, Stage.withdrawn}),
    Stage.hired: frozenset(),
    Stage.rejected: frozenset(),
    Stage.withdrawn: frozenset(),
}

class StageTransition(Input):
    expected_stage: Stage
    expected_event_id: Positive
    to_stage: Stage
    reason: Annotated[str, Field(min_length=1, max_length=1000)] | None = None


class DueState(StrEnum):
    overdue = "overdue"
    today = "today"
    upcoming = "upcoming"
    not_scheduled = "not_scheduled"


TERMINAL_STAGES = tuple(stage.value for stage, allowed in TRANSITIONS.items() if not allowed)
