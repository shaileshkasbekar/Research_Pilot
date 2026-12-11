"""Pydantic models that validate API input and shape API output."""
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, field_validator


def _as_utc(value: datetime) -> datetime:
    """MySQL/SQLite return naive datetimes; all stored times are UTC, so label them as such."""
    return value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value


UTCDateTime = Annotated[datetime, AfterValidator(_as_utc)]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# ---------- auth ----------
class RegisterRequest(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=8, max_length=72)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name cannot be empty")
        return v


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=72)


class UserOut(ORMModel):
    id: int
    email: str
    full_name: str
    created_at: UTCDateTime


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- research ----------
class ResearchCreate(BaseModel):
    topic: str = Field(min_length=10, max_length=1000)
    depth: Literal["quick", "detailed", "deep"] = "quick"
    require_plan_approval: bool = False

    @field_validator("topic")
    @classmethod
    def clean_topic(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 10:
            raise ValueError("Please describe your research topic in at least 10 characters")
        return v


class QuestionEdit(BaseModel):
    question: str = Field(min_length=5, max_length=400)
    search_queries: list[str] = Field(min_length=1, max_length=4)

    @field_validator("search_queries")
    @classmethod
    def clean_queries(cls, v: list[str]) -> list[str]:
        v = [q.strip()[:150] for q in v if q.strip()]
        if not v:
            raise ValueError("Each question needs at least one search query")
        return v


class ApproveRequest(BaseModel):
    questions: list[QuestionEdit] | None = Field(default=None, min_length=1, max_length=10)


class QuestionOut(ORMModel):
    id: int
    position: int
    question: str
    search_queries: list[str]


class SourceOut(ORMModel):
    id: int
    citation_number: int
    url: str
    title: str
    domain: str
    published_date: str | None
    snippet: str | None
    credibility_score: float
    credibility_label: str
    credibility_reason: str | None
    fetch_status: str
    found_by_query: str | None


class VerificationOut(ORMModel):
    status: str
    supporting_sources: list[int]
    contradicting_sources: list[int]
    explanation: str | None


class ClaimOut(BaseModel):
    id: int
    claim_key: str
    claim: str
    claim_type: str
    supporting_quote: str
    question_index: int | None
    source_number: int
    verification: VerificationOut | None


class LogOut(ORMModel):
    id: int
    agent: str
    level: str
    message: str
    details: dict | None
    created_at: UTCDateTime


class ProjectSummary(ORMModel):
    id: int
    topic: str
    depth: str
    status: str
    current_stage: str | None
    require_plan_approval: bool
    created_at: UTCDateTime
    completed_at: UTCDateTime | None
    error_message: str | None
    metrics: dict | None
    report_available: bool = False


class ProjectDetail(ProjectSummary):
    plan: dict | None
    analysis: dict | None
    questions: list[QuestionOut]
    sources: list[SourceOut]
    claims: list[ClaimOut]
    logs: list[LogOut]


class ReportOut(ORMModel):
    id: int
    project_id: int
    version: int
    title: str
    content: dict
    citation_stats: dict | None
    created_at: UTCDateTime


class ReportVersionOut(ORMModel):
    id: int
    version: int
    title: str
    created_at: UTCDateTime
