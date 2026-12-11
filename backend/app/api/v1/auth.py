from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import delete, select

from app.config import get_settings
from app.core import security
from app.core.permissions import COOKIE, CurrentUser, Db, audit
from app.models import LoginSession, Membership, Organization, User

router = APIRouter(prefix="/auth", tags=["auth"])
login_limiter = security.RateLimiter()


class Credentials(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(max_length=200)

    @field_validator("email")
    @classmethod
    def normalize(cls, value: str) -> str:
        value = value.strip().lower()
        name, _, domain = value.partition("@")
        if not name or "." not in domain or " " in value:
            raise ValueError("Enter a valid email address.")
        return value


class Registration(Credentials):
    password: str = Field(min_length=10, max_length=200)
    organization_name: str = Field(min_length=1, max_length=200)


def _profile(session: Db, user: User) -> dict:
    rows = session.execute(
        select(Organization.id, Organization.name, Membership.role)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user.id)
        .order_by(Organization.id)
    )
    return {
        "id": user.id,
        "email": user.email,
        "organizations": [{"id": i, "name": n, "role": r} for i, n, r in rows],
    }


def _start_session(session: Db, response: Response, user: User) -> None:
    settings = get_settings()
    token = security.new_token()
    lifetime = timedelta(hours=settings.session_hours)
    session.add(
        LoginSession(
            token_hash=security.token_hash(token),
            user_id=user.id,
            expires_at=datetime.now(UTC) + lifetime,
        )
    )
    session.execute(delete(LoginSession).where(LoginSession.expires_at < datetime.now(UTC)))
    response.set_cookie(
        COOKIE,
        token,
        max_age=int(lifetime.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.app_env == "production",
    )


@router.post("/register", status_code=201)
def register(body: Registration, response: Response, session: Db) -> dict:
    if not get_settings().allow_signup:
        raise HTTPException(403, "Sign-up is disabled on this server.")
    if session.scalar(select(User).where(User.email == body.email)):
        raise HTTPException(409, "An account with this email already exists.")
    user = User(email=body.email, password_hash=security.hash_password(body.password))
    organization = Organization(name=body.organization_name.strip())
    session.add_all([user, organization])
    session.flush()
    session.add(Membership(organization_id=organization.id, user_id=user.id, role="owner"))
    audit(session, organization.id, user.id, "organization.created")
    _start_session(session, response, user)
    session.commit()
    return _profile(session, user)


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, session: Db) -> dict:
    client = request.client.host if request.client else ""
    if not login_limiter.allow(f"{client}|{body.email}"):
        raise HTTPException(429, "Too many attempts. Try again in a few minutes.")
    user = session.scalar(select(User).where(User.email == body.email))
    valid = security.verify_password(
        body.password, user.password_hash if user else security.DUMMY_HASH
    )
    if user is None or not valid:
        raise HTTPException(401, "Wrong email or password.")
    _start_session(session, response, user)
    session.commit()
    return _profile(session, user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, session: Db) -> None:
    token = request.cookies.get(COOKIE)
    if token:
        session.execute(
            delete(LoginSession).where(LoginSession.token_hash == security.token_hash(token))
        )
        session.commit()
    response.delete_cookie(COOKIE)


@router.get("/me")
def me(user: CurrentUser, session: Db) -> dict:
    return _profile(session, user)
