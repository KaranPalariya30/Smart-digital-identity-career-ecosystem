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


class Credential(BaseModel):
    credential_id: str
    certificate_name: str
    certificate_type: str | None
    issued_at: str
    status: str
    issuer: str | None
    skills: list[str]


class CredentialReport(BaseModel):
    verified_skills: list[str]
    credentials: list[Credential]


class Organization(BaseModel):
    model_config = ConfigDict(extra="forbid", from_attributes=True)

    organization: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)]
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=100)] | None = None
    website: Annotated[str, StringConstraints(strip_whitespace=True, max_length=200,
                                              pattern=r"^https?://\S+$")] | None = None


class CandidateSummary(BaseModel):
    candidate_id: int
    name: str
    graduation_year: int
    availability: str
    self_reported_skills: list[str]
    project_lines: int
    experience_lines: int
    shortlisted: bool


class CandidateList(BaseModel):
    total: int
    candidates: list[CandidateSummary]


class CandidateDetail(BaseModel):
    candidate_id: int
    name: str
    graduation_year: int
    availability: str
    projects: list[str]
    experience: list[str]
    education: list[str]
    shortlisted: bool
    # Three levels of evidence for skills, kept apart on purpose.
    verified_skills: list[str]        # from credentials that pass the chain check now
    mentioned_in_work: list[str]      # self-reported and named in projects or experience
    self_reported_only: list[str]     # claimed, with nothing else behind it
    credential_check: Literal["ok", "unavailable"]
    credentials: list[Credential]


class ShortlistNote(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] = ""


class ShortlistItem(BaseModel):
    candidate_id: int
    name: str
    note: str
    created_at: datetime


class Activity(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    at: datetime
    action: str
    candidate_id: int | None
    outcome: str
    detail: str | None


class RequirementText(BaseModel):
    model_config = ConfigDict(extra="forbid")

    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=2000)]


class Requirements(BaseModel):
    """What the agent understood. The recruiter can correct it before searching."""
    required_skills: list[str]
    preferred_skills: list[str]
    graduation_year: int | None
    availability: Literal["internship", "full_time"] | None
    requires_project: bool
    prefer_verified: bool
    limit: int
    notes: list[str]     # assumptions and anything that was not applied


class SearchCriteria(BaseModel):
    # Unknown fields are refused, so a caller cannot supply scores or verified skills.
    model_config = ConfigDict(extra="forbid")

    required_skills: Annotated[list[Skill], Field(min_length=1, max_length=20)]
    preferred_skills: Annotated[list[Skill], Field(max_length=20)] = []
    graduation_year: int | None = Field(None, ge=2000, le=2100)
    availability: Literal["internship", "full_time"] | None = None
    requires_project: bool = False
    limit: int = Field(10, ge=1, le=50)
    # Returned by /requirements and accepted back; they do not change the ranking.
    prefer_verified: bool = False
    notes: list[str] = []


class Signal(BaseModel):
    signal: str
    weight: float
    points: float
    matched: list[str]
    missing: list[str]
    note: str | None = None


class RankedCandidate(BaseModel):
    candidate_id: int
    name: str
    graduation_year: int
    availability: str
    score: float
    summary: str
    breakdown: list[Signal]
    verified_skills: list[str]
    credential_check: Literal["ok", "unavailable"]
    shortlisted: bool


class SearchResult(BaseModel):
    search_id: int
    criteria: SearchCriteria
    eligible: int
    warnings: list[str]
    results: list[RankedCandidate]


class Question(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=500)]
    candidate_id: int | None = None     # what "this candidate" refers to


class Answer(BaseModel):
    intent: Literal["why", "compare", "missing", "verified", "projects", "unknown"]
    answer: str                         # built from stored results by code
    narrative: str | None = None        # optional LLM rewording of the answer
    candidate_ids: list[int]
