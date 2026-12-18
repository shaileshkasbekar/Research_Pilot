"""Normalized relational schema.

users ─┬─< research_projects ─┬─< research_questions
       │                      ├─< sources ──< evidence ── verification (1:1)
       │                      ├─< reports (versioned)
       │                      ├─< report_questions (questions asked about a report)
       │                      └─< agent_logs
       └─< documents (uploads; attached to a project when research starts)

ChromaDB passages carry metadata (project_id, citation_number) which together
form a unique key into the `sources` table.
"""
from datetime import datetime, timezone

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.mysql import MEDIUMTEXT
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.session import Base

DEPTHS = ("quick", "detailed", "deep")
PROJECT_STATUSES = ("queued", "planning", "awaiting_approval", "running", "completed", "failed", "cancelled")
VERIFICATION_STATUSES = ("supported", "partially_supported", "contradicted", "unverified")


# MySQL TEXT holds only 64 KB; page content and report markdown can be larger (MEDIUMTEXT = 16 MB).
LongText = Text().with_variant(MEDIUMTEXT(), "mysql")


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _in(col: str, values: tuple[str, ...]) -> str:
    return f"{col} IN (" + ",".join(f"'{v}'" for v in values) + ")"


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow, nullable=False
    )


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(120), nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # v2.1: email verification (a signed link is sent at registration and from Settings)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, server_default="0")
    email_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    projects: Mapped[list["ResearchProject"]] = relationship(
        back_populates="owner", cascade="all, delete-orphan", passive_deletes=True
    )


class ResearchProject(TimestampMixin, Base):
    __tablename__ = "research_projects"
    __table_args__ = (
        CheckConstraint(_in("depth", DEPTHS), name="ck_project_depth"),
        CheckConstraint(_in("status", PROJECT_STATUSES), name="ck_project_status"),
        Index("ix_projects_owner_created", "owner_id", "created_at"),
        Index("ix_projects_owner_status", "owner_id", "status"),
        UniqueConstraint("share_token", name="uq_projects_share_token"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    topic: Mapped[str] = mapped_column(Text, nullable=False)
    depth: Mapped[str] = mapped_column(String(16), nullable=False, default="quick")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    current_stage: Mapped[str | None] = mapped_column(String(64))
    require_plan_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    plan: Mapped[dict | None] = mapped_column(JSON)
    analysis: Mapped[dict | None] = mapped_column(JSON)
    # v2: technical / business / ethical / critical viewpoints, each tied to cited claims
    perspectives: Mapped[dict | None] = mapped_column(JSON)
    # v2: follow-up research. `follow_up_round` counts completed follow-ups; `follow_up` holds
    # the pending request ({"question_positions": [...], "requested_at": ...}) while it runs.
    follow_up_round: Mapped[int] = mapped_column(Integer, default=0, nullable=False, server_default="0")
    follow_up: Mapped[dict | None] = mapped_column(JSON)
    metrics: Mapped[dict | None] = mapped_column(JSON)
    # v2.1: academic papers (arXiv, PubMed, Semantic Scholar) searched alongside the web
    include_academic: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, server_default="0")
    # v2.1: read-only public link to the latest report; NULL = not shared
    share_token: Mapped[str | None] = mapped_column(String(64))
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # v2.1: scheduled refresh. Every `refresh_interval_days` the project searches its questions
    # again for new sources and writes a new report version (counted in `refresh_count`).
    refresh_interval_days: Mapped[int | None] = mapped_column(Integer)
    next_refresh_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    refresh_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False, server_default="0")
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    owner: Mapped[User] = relationship(back_populates="projects")
    questions: Mapped[list["ResearchQuestion"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="ResearchQuestion.position"
    )
    sources: Mapped[list["Source"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="Source.citation_number"
    )
    evidence: Mapped[list["Evidence"]] = relationship(cascade="all, delete-orphan", passive_deletes=True)
    reports: Mapped[list["Report"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="Report.version"
    )
    logs: Mapped[list["AgentLog"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="AgentLog.id"
    )
    documents: Mapped[list["Document"]] = relationship(
        cascade="all, delete-orphan", passive_deletes=True, order_by="Document.id"
    )


class Document(Base):
    """A file the user uploaded (PDF, Word, text). Its extracted text becomes a research source."""

    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    # NULL until a research run uses it; deleting the project deletes its documents.
    project_id: Mapped[int | None] = mapped_column(ForeignKey("research_projects.id", ondelete="CASCADE"), index=True)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    pages: Mapped[int | None] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(LongText, nullable=False)
    text_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ReportQuestion(Base):
    """A question asked about a finished report, answered only from the project's sources."""

    __tablename__ = "report_questions"
    __table_args__ = (Index("ix_report_questions_project_id_id", "project_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("research_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    report_version: Mapped[int | None] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[dict] = mapped_column(JSON, nullable=False)  # {answer, citations, confidence, ...}
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class ResearchQuestion(Base):
    __tablename__ = "research_questions"
    __table_args__ = (UniqueConstraint("project_id", "position", name="uq_question_position"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("research_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    search_queries: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Source(Base):
    __tablename__ = "sources"
    __table_args__ = (
        UniqueConstraint("project_id", "citation_number", name="uq_source_citation"),
        # MySQL cannot put a unique index on a long URL (index size limit), so
        # uniqueness is enforced on a SHA-256 hash of the normalized URL instead.
        UniqueConstraint("project_id", "url_hash", name="uq_source_url"),
        CheckConstraint("credibility_score >= 0 AND credibility_score <= 1", name="ck_source_credibility"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("research_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    citation_number: Mapped[int] = mapped_column(Integer, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    normalized_url: Mapped[str] = mapped_column(Text, nullable=False)
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False, default="")
    domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    published_date: Mapped[str | None] = mapped_column(String(32))
    snippet: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str | None] = mapped_column(LongText)
    content_hash: Mapped[str | None] = mapped_column(String(64))
    credibility_score: Mapped[float] = mapped_column(Float, default=0.5, nullable=False)
    credibility_label: Mapped[str] = mapped_column(String(16), default="medium", nullable=False)
    credibility_reason: Mapped[str | None] = mapped_column(Text)
    # v2 source evaluation: author (when the page states one), primary/secondary/tertiary,
    # and the transparent factor breakdown behind the credibility indicator.
    author: Mapped[str | None] = mapped_column(String(255))
    source_type: Mapped[str] = mapped_column(String(16), default="unknown", nullable=False, server_default="unknown")
    evaluation: Mapped[dict | None] = mapped_column(JSON)
    fetch_status: Mapped[str] = mapped_column(String(16), default="full", nullable=False)  # full | snippet
    found_by_query: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class Evidence(Base):
    """An extracted claim plus the passage that supports it in its origin source."""

    __tablename__ = "evidence"
    __table_args__ = (UniqueConstraint("project_id", "claim_key", name="uq_evidence_claim_key"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("research_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"), nullable=False, index=True)
    claim_key: Mapped[str] = mapped_column(String(32), nullable=False)
    claim: Mapped[str] = mapped_column(Text, nullable=False)
    claim_type: Mapped[str] = mapped_column(String(16), nullable=False, default="fact")
    supporting_quote: Mapped[str] = mapped_column(Text, nullable=False)
    question_index: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)

    source: Mapped[Source] = relationship()
    verification: Mapped["Verification | None"] = relationship(
        back_populates="evidence", cascade="all, delete-orphan", passive_deletes=True, uselist=False
    )


class Verification(TimestampMixin, Base):
    __tablename__ = "verification"
    __table_args__ = (CheckConstraint(_in("status", VERIFICATION_STATUSES), name="ck_verification_status"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    evidence_id: Mapped[int] = mapped_column(
        ForeignKey("evidence.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    status: Mapped[str] = mapped_column(String(24), nullable=False, index=True)
    supporting_sources: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    contradicting_sources: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text)

    evidence: Mapped[Evidence] = relationship(back_populates="verification")


class Report(Base):
    __tablename__ = "reports"
    __table_args__ = (UniqueConstraint("project_id", "version", name="uq_report_version"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("research_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[dict] = mapped_column(JSON, nullable=False)
    markdown: Mapped[str] = mapped_column(LongText, nullable=False)
    citation_stats: Mapped[dict | None] = mapped_column(JSON)
    # v2: why this version exists, origin = initial | follow_up | refresh, and what changed versus the previous version
    origin: Mapped[str] = mapped_column(String(16), default="initial", nullable=False, server_default="initial")
    changes: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False)


class AgentLog(Base):
    __tablename__ = "agent_logs"
    # The live event stream reads "logs of project X with id > last seen", so index both columns together.
    __table_args__ = (Index("ix_logs_project_id_id", "project_id", "id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("research_projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent: Mapped[str] = mapped_column(String(64), nullable=False)
    level: Mapped[str] = mapped_column(String(16), nullable=False, default="info")
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, nullable=False, index=True)
