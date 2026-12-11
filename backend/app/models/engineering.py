from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt


def _repository_fk() -> Mapped[int]:
    return mapped_column(ForeignKey("repositories.id", ondelete="CASCADE"), index=True)


class PullRequest(CreatedAt, Base):
    __tablename__ = "pull_requests"
    __table_args__ = (UniqueConstraint("repository_id", "number"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    repository_id: Mapped[int] = _repository_fk()
    number: Mapped[int]
    title: Mapped[str] = mapped_column(String(500))
    author: Mapped[str] = mapped_column(String(100), default="")
    state: Mapped[str] = mapped_column(String(20), default="open")
    head_sha: Mapped[str] = mapped_column(String(64), default="")


class Analysis(CreatedAt, Base):
    """One run. The report is a snapshot and is never rewritten."""

    __tablename__ = "analyses"

    id: Mapped[int] = mapped_column(primary_key=True)
    pull_request_id: Mapped[int] = mapped_column(
        ForeignKey("pull_requests.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="queued")
    error: Mapped[str | None] = mapped_column(Text)
    report: Mapped[dict | None] = mapped_column(JSON)
    explanation: Mapped[dict | None] = mapped_column(JSON)
    score: Mapped[float | None]
    category: Mapped[str | None] = mapped_column(String(20))
    readiness: Mapped[str | None] = mapped_column(String(30))
    # What happened after release, recorded by a person: the label for future ML.
    outcome: Mapped[str | None] = mapped_column(String(20))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class EvidenceUpload(CreatedAt, Base):
    __tablename__ = "evidence_uploads"

    id: Mapped[int] = mapped_column(primary_key=True)
    repository_id: Mapped[int] = _repository_fk()
    commit_sha: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(20))  # coverage | junit
    data: Mapped[dict] = mapped_column(JSON)


class Incident(CreatedAt, Base):
    __tablename__ = "incidents"

    id: Mapped[int] = mapped_column(primary_key=True)
    repository_id: Mapped[int] = _repository_fk()
    title: Mapped[str] = mapped_column(String(300))
    occurred_on: Mapped[date] = mapped_column(Date)
    files: Mapped[list] = mapped_column(JSON)


class AuditLog(CreatedAt, Base):
    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    action: Mapped[str] = mapped_column(String(60))
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
