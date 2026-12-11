"""Who is calling, and what they may touch. Every data lookup goes through here."""

from datetime import UTC, datetime
from typing import Annotated

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.security import token_hash
from app.db.session import get_session
from app.models import (
    ROLES,
    Analysis,
    AuditLog,
    LoginSession,
    Membership,
    PullRequest,
    Repository,
    User,
)

COOKIE = "changeguard_session"
Db = Annotated[Session, Depends(get_session)]


def current_user(request: Request, session: Db) -> User:
    token = request.cookies.get(COOKIE)
    header = request.headers.get("authorization", "")
    if header.startswith("Bearer "):
        token = header.removeprefix("Bearer ")
    login = session.get(LoginSession, token_hash(token)) if token else None
    if login is not None:
        expires = login.expires_at
        if expires.tzinfo is None:  # SQLite drops the zone
            expires = expires.replace(tzinfo=UTC)
        if expires > datetime.now(UTC):
            return session.get(User, login.user_id)
    raise HTTPException(401, "Sign in to continue.")


CurrentUser = Annotated[User, Depends(current_user)]


def require_role(session: Session, user: User, organization_id: int, minimum: str) -> str:
    membership = session.get(Membership, (organization_id, user.id))
    if membership is None:
        # 404 rather than 403: do not confirm that another tenant's record exists.
        raise HTTPException(404, "Not found.")
    if ROLES.index(membership.role) < ROLES.index(minimum):
        raise HTTPException(403, f"This needs the {minimum} role.")
    return membership.role


def get_repository(session: Session, user: User, repository_id: int, minimum="viewer"):
    repository = session.get(Repository, repository_id)
    if repository is None:
        raise HTTPException(404, "Not found.")
    require_role(session, user, repository.organization_id, minimum)
    return repository


def get_pull_request(session: Session, user: User, pull_id: int, minimum="viewer"):
    pull = session.get(PullRequest, pull_id)
    if pull is None:
        raise HTTPException(404, "Not found.")
    return pull, get_repository(session, user, pull.repository_id, minimum)


def get_analysis(session: Session, user: User, analysis_id: int, minimum="viewer"):
    analysis = session.get(Analysis, analysis_id)
    if analysis is None:
        raise HTTPException(404, "Not found.")
    pull, repository = get_pull_request(session, user, analysis.pull_request_id, minimum)
    return analysis, pull, repository


def audit(session: Session, organization_id: int, user_id: int | None, action: str, **detail):
    session.add(
        AuditLog(organization_id=organization_id, user_id=user_id, action=action, detail=detail)
    )
