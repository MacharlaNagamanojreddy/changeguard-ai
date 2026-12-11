from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select

from app.core.permissions import CurrentUser, Db, audit, require_role
from app.models import AuditLog, Membership, Organization, User

router = APIRouter(tags=["organizations"])


class NewMember(BaseModel):
    email: str
    role: Literal["viewer", "member", "admin", "owner"] = "member"


@router.get("/organizations")
def list_organizations(user: CurrentUser, session: Db) -> list[dict]:
    rows = session.execute(
        select(Organization.id, Organization.name, Membership.role)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user.id)
        .order_by(Organization.id)
    )
    return [{"id": i, "name": n, "role": r} for i, n, r in rows]


@router.get("/organizations/{organization_id}/members")
def list_members(organization_id: int, user: CurrentUser, session: Db) -> list[dict]:
    require_role(session, user, organization_id, "viewer")
    rows = session.execute(
        select(User.id, User.email, Membership.role)
        .join(Membership, Membership.user_id == User.id)
        .where(Membership.organization_id == organization_id)
        .order_by(User.email)
    )
    return [{"user_id": i, "email": e, "role": r} for i, e, r in rows]


def _keep_an_owner(session: Db, membership: Membership) -> None:
    owners = session.scalar(
        select(func.count())
        .select_from(Membership)
        .where(Membership.organization_id == membership.organization_id, Membership.role == "owner")
    )
    if membership.role == "owner" and owners == 1:
        raise HTTPException(409, "An organization needs at least one owner.")


@router.post("/organizations/{organization_id}/members", status_code=201)
def set_member(organization_id: int, body: NewMember, user: CurrentUser, session: Db) -> dict:
    my_role = require_role(session, user, organization_id, "admin")
    other = session.scalar(select(User).where(User.email == body.email.strip().lower()))
    if other is None:
        raise HTTPException(404, "No account uses this email. They need to register first.")
    membership = session.get(Membership, (organization_id, other.id))
    if my_role != "owner" and (body.role == "owner" or (membership and membership.role == "owner")):
        raise HTTPException(403, "Only an owner can change owners.")
    if membership is None:
        session.add(Membership(organization_id=organization_id, user_id=other.id, role=body.role))
    else:
        if body.role != "owner":
            _keep_an_owner(session, membership)
        membership.role = body.role
    audit(session, organization_id, user.id, "member.set", member=other.email, role=body.role)
    session.commit()
    return {"user_id": other.id, "email": other.email, "role": body.role}


@router.delete("/organizations/{organization_id}/members/{user_id}", status_code=204)
def remove_member(organization_id: int, user_id: int, user: CurrentUser, session: Db) -> None:
    my_role = require_role(session, user, organization_id, "admin")
    membership = session.get(Membership, (organization_id, user_id))
    if membership is None:
        raise HTTPException(404, "Not found.")
    if membership.role == "owner" and my_role != "owner":
        raise HTTPException(403, "Only an owner can remove an owner.")
    _keep_an_owner(session, membership)
    removed = session.get(User, user_id)
    session.delete(membership)
    audit(session, organization_id, user.id, "member.removed", member=removed.email)
    session.commit()


@router.get("/audit-logs")
def audit_logs(organization_id: int, user: CurrentUser, session: Db, limit: int = 100) -> list:
    require_role(session, user, organization_id, "admin")
    rows = session.execute(
        select(AuditLog, User.email)
        .outerjoin(User, User.id == AuditLog.user_id)
        .where(AuditLog.organization_id == organization_id)
        .order_by(AuditLog.id.desc())
        .limit(max(1, min(limit, 500)))
    )
    return [
        {
            "id": log.id,
            "action": log.action,
            "user": email,
            "detail": log.detail,
            "created_at": log.created_at,
        }
        for log, email in rows
    ]
