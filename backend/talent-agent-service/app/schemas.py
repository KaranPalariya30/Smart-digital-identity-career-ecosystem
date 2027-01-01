import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, StringConstraints

_EMAIL = re.compile(r"\S+@\S+\.\w+")
_PHONE = re.compile(r"(?<!\d)(?:\+?91[ -]?)?[6-9]\d{4}[ -]?\d{5}(?!\d)|\+\d[\d ()-]{8,}\d")


def _no_contacts(value: str) -> str:
    if _EMAIL.search(value) or _PHONE.search(value):
        raise ValueError("Remove email addresses and phone numbers: recruiters can see this text.")
    return value


Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600),
                 AfterValidator(_no_contacts)]
Skill = Annotated[str, StringConstraints(strip_whitespace=True, to_lower=True,
                                         min_length=1, max_length=50)]
Lines = Annotated[list[Line], Field(max_length=40)]


class VisibilityUpdate(BaseModel):
    # Unknown fields are refused, so nobody can submit e.g. "verified_skills".
    model_config = ConfigDict(extra="forbid")

    consent: Literal[True]
    graduation_year: int = Field(ge=2000, le=2100)
    availability: Literal["internship", "full_time", "both", "not_looking"]
    skills: Annotated[list[Skill], Field(max_length=100)]
    projects: Lines = []
    experience: Lines = []
    education: Lines = []


class Profile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    name: str
    graduation_year: int
    availability: str
    skills: list[str]
    projects: list[str]
    experience: list[str]
    education: list[str]
    updated_at: datetime


class Consent(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    policy_version: str
    granted_at: datetime
    withdrawn_at: datetime | None


class Visibility(BaseModel):
    visible: bool
    policy_version: str
    shared_with_recruiters: list[str]
    profile: Profile | None
    consent_history: list[Consent]
