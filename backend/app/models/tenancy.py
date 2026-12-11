from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, CreatedAt

ROLES = ("viewer", "member", "admin", "owner")  # lowest to highest


class Organization(CreatedAt, Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))


class User(CreatedAt, Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(300))


class Membership(CreatedAt, Base):
    __tablename__ = "memberships"

    organization_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="CASCADE"), primary_key=True
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    role: Mapped[str] = mapped_column(String(20))


class LoginSession(CreatedAt, Base):
    __tablename__ = "login_sessions"

    # SHA-256 of the cookie value, so a database leak does not leak live sessions.
    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class GitHubInstallation(CreatedAt, Base):
    __tablename__ = "github_installations"
    __table_args__ = (UniqueConstraint("organization_id", "installation_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    installation_id: Mapped[int] = mapped_column(BigInteger)
    account: Mapped[str] = mapped_column(String(200))
    # What the linking admin could see on GitHub; nothing else may be used.
    repository_ids: Mapped[list] = mapped_column(JSON, default=list)


class Repository(CreatedAt, Base):
    __tablename__ = "repositories"
    # Two organizations may connect the same GitHub repository, each with its own data.
    __table_args__ = (UniqueConstraint("organization_id", "full_name"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    organization_id: Mapped[int] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    github_id: Mapped[int | None] = mapped_column(BigInteger)  # None for demo data
    full_name: Mapped[str] = mapped_column(String(300))
    critical_paths: Mapped[list] = mapped_column(JSON, default=list)
