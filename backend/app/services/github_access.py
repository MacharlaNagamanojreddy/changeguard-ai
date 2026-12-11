"""Pick the GitHub credential that an organization is entitled to use."""

from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.integrations.github.client import GitHubClient, GitHubError
from app.models import GitHubInstallation, Repository


def installations(session: Session, organization_id: int) -> list[GitHubInstallation]:
    return list(
        session.scalars(
            select(GitHubInstallation)
            .where(GitHubInstallation.organization_id == organization_id)
            .order_by(GitHubInstallation.id)
        )
    )


def installation_for(session: Session, organization_id: int, github_id: int) -> int | None:
    for grant in installations(session, organization_id):
        if github_id in grant.repository_ids:
            return grant.installation_id
    return None


def check_visibility(info: dict, granted: bool = False) -> None:
    """The server token is shared by everyone, so it must not open private repositories."""
    if info.get("private") and not granted and not get_settings().github_allow_private:
        raise GitHubError(
            "Private repositories need the GitHub App. The server token is shared by all "
            "organizations; set GITHUB_ALLOW_PRIVATE=true only for a single-organization install.",
            403,
        )


def client_for(
    session: Session, github: Callable[..., GitHubClient], repository: Repository
) -> tuple[GitHubClient, bool]:
    """(client, whether the organization's own installation grants this repository)."""
    installation = installation_for(session, repository.organization_id, repository.github_id)
    if installation is None:
        return github(), False
    return github(installation, repository.github_id), True


def find_repository(
    session: Session, github: Callable[..., GitHubClient], organization_id: int, full_name: str
) -> dict:
    for grant in installations(session, organization_id):
        try:
            with github(grant.installation_id) as client:
                info = client.repository(full_name)
        except GitHubError:
            continue
        # Any token can read public repositories, so the grant list decides.
        if info["id"] in grant.repository_ids:
            return info
    with github() as client:
        info = client.repository(full_name)
    check_visibility(info)
    return info
