"""Pydantic models that validate API input and shape API output."""
from datetime import datetime, timezone
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.tools.sanitize import clean_title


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


class ProfileUpdate(BaseModel):
    full_name: str = Field(min_length=1, max_length=120)

    @field_validator("full_name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name cannot be empty")
        return v


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=8, max_length=72)


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=72)


class UserOut(ORMModel):
    id: int
    email: str
    full_name: str
    email_verified: bool = False
    created_at: UTCDateTime


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=2000)
    new_password: str = Field(min_length=8, max_length=72)


class TokenRequest(BaseModel):
    token: str = Field(min_length=10, max_length=2000)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


# ---------- research ----------
class ResearchCreate(BaseModel):
    topic: str = Field(min_length=10, max_length=1000)
    depth: Literal["quick", "detailed", "deep"] = "quick"
    require_plan_approval: bool = False
    include_academic: bool = False  # also search arXiv, PubMed and Semantic Scholar
    document_ids: list[int] = Field(default_factory=list, max_length=10)  # uploaded documents to use as sources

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


class FollowUpRequest(BaseModel):
    questions: list[str] = Field(min_length=1, max_length=5)

    @field_validator("questions")
    @classmethod
    def clean_questions(cls, v: list[str]) -> list[str]:
        out, seen = [], set()
        for q in v:
            q = " ".join(q.split())[:400]
            if len(q) < 5:
                raise ValueError("Each follow-up question needs at least 5 characters")
            if q.lower() not in seen:
                seen.add(q.lower())
                out.append(q)
        return out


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
    author: str | None = None
    source_type: str = "unknown"
    evaluation: dict | None = None

    @field_validator("title")
    @classmethod
    def _plain_title(cls, value: str) -> str:
        # Older rows may hold titles with markup in them; always serve plain text.
        return clean_title(value) or value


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
    follow_up_round: int = 0
    report_available: bool = False
    include_academic: bool = False
    shared: bool = False
    refresh_interval_days: int | None = None
    next_refresh_at: UTCDateTime | None = None
    refresh_count: int = 0


class ProjectDetail(ProjectSummary):
    plan: dict | None
    analysis: dict | None
    perspectives: dict | None = None
    follow_up: dict | None = None
    share_token: str | None = None
    documents: list["DocumentOut"] = []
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
    origin: str = "initial"
    changes: dict | None = None
    created_at: UTCDateTime


class ReportVersionOut(ORMModel):
    id: int
    version: int
    title: str
    origin: str = "initial"
    created_at: UTCDateTime


class ProjectPage(BaseModel):
    items: list[ProjectSummary]
    total: int
    page: int
    page_size: int


# ---------- v2.1: documents, sharing, questions, schedule ----------
class DocumentOut(ORMModel):
    id: int
    filename: str
    content_type: str
    size_bytes: int
    pages: int | None
    chars: int = 0
    project_id: int | None
    created_at: UTCDateTime


class ShareOut(BaseModel):
    token: str
    path: str  # website path, e.g. /shared/<token>
    url: str  # full link built from APP_BASE_URL
    shared_at: UTCDateTime


class PublicReportOut(BaseModel):
    topic: str
    depth: str
    title: str
    version: int
    content: dict
    citation_stats: dict | None
    created_at: UTCDateTime
    shared_at: UTCDateTime | None


class AskRequest(BaseModel):
    question: str = Field(min_length=5, max_length=500)

    @field_validator("question")
    @classmethod
    def clean_question(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 5:
            raise ValueError("Please ask a question of at least 5 characters")
        return v


class ReportQuestionOut(ORMModel):
    id: int
    report_version: int | None
    question: str
    answer: dict
    created_at: UTCDateTime


class ScheduleRequest(BaseModel):
    # null turns the schedule off
    interval_days: int | None = Field(default=None, ge=1, le=90)


class StreamTokenOut(BaseModel):
    token: str
    expires_in: int


class ProgressOut(BaseModel):
    id: int
    status: str
    current_stage: str | None
    stage_index: int
    stage_count: int
    stage_label: str
    percent: int
    counts: dict
    error_message: str | None
    follow_up: dict | None
    last_log_id: int


# ProjectDetail refers to DocumentOut, which is defined after it.
ProjectDetail.model_rebuild()
