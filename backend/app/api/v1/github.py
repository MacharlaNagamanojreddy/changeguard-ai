from fastapi import APIRouter, HTTPException
from fastapi.responses import RedirectResponse
from sqlalchemy import select

from app.api.deps import AppAuthDep
from app.config import get_settings
from app.core.permissions import CurrentUser, Db, audit, require_role
from app.integrations.github.client import GitHubError
from app.models import GitHubInstallation
from app.services.github_access import installations

router = APIRouter(prefix="/github", tags=["github"])


@router.get("/status")
def status(organization_id: int, user: CurrentUser, session: Db, app: AppAuthDep) -> dict:
    require_role(session, user, organization_id, "viewer")
    return {
        "app_configured": app is not None,
        "server_token": bool(get_settings().github_token),
        "installations": [
            {"account": item.account, "repositories": len(item.repository_ids)}
            for item in installations(session, organization_id)
        ],
    }


@router.get("/install")
def install(organization_id: int, user: CurrentUser, session: Db, app: AppAuthDep) -> dict:
    require_role(session, user, organization_id, "admin")
    if app is None:
        raise HTTPException(409, "No GitHub App is configured on this server.")
    return {"url": app.install_url(organization_id, user.id)}


@router.get("/callback")
def callback(
    code: str,
    installation_id: int,
    state: str,
    user: CurrentUser,
    session: Db,
    app: AppAuthDep,
) -> RedirectResponse:
    """Where GitHub sends the admin after installing the app."""
    if app is None:
        raise HTTPException(409, "No GitHub App is configured on this server.")
    try:
        organization_id = app.read_state(state, user.id)
        require_role(session, user, organization_id, "admin")
        account, repository_ids = app.user_access(code, installation_id)
    except GitHubError as error:
        raise HTTPException(error.status, str(error)) from error
    grant = session.scalar(
        select(GitHubInstallation).where(
            GitHubInstallation.organization_id == organization_id,
            GitHubInstallation.installation_id == installation_id,
        )
    )
    if grant is None:
        grant = GitHubInstallation(organization_id=organization_id, installation_id=installation_id)
        session.add(grant)
    grant.account, grant.repository_ids = account, repository_ids
    audit(session, organization_id, user.id, "github.linked", account=account)
    session.commit()
    return RedirectResponse("/settings?github=connected", 303)
