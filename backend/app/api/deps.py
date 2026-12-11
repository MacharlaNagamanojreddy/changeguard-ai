"""Dependencies that tests replace."""

from collections.abc import Callable
from pathlib import Path
from typing import Annotated

from fastapi import Depends
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.session import get_engine
from app.integrations.github.app_auth import AppAuth
from app.integrations.github.client import GitHubClient


def session_factory() -> Callable[[], Session]:
    """For work that outlives the request."""
    return lambda: Session(get_engine())


def app_auth() -> AppAuth | None:
    s = get_settings()
    key = s.github_app_private_key
    if not key and s.github_app_private_key_path:
        key = Path(s.github_app_private_key_path).expanduser().read_text()
    values = (s.github_app_id, s.github_app_slug, key, s.github_app_client_id,
              s.github_app_client_secret)  # fmt: skip
    return AppAuth(*values) if all(values) else None


AppAuthDep = Annotated[AppAuth | None, Depends(app_auth)]


def github_factory(app: AppAuthDep = None) -> Callable[..., GitHubClient]:
    """make() uses the server token; make(installation, repository) uses the GitHub App."""

    def make(installation_id: int | None = None, repository_id: int | None = None):
        if installation_id is None:
            return GitHubClient(get_settings().github_token)
        return GitHubClient(app.installation_token(installation_id, repository_id))

    return make


SessionFactory = Annotated[Callable[[], Session], Depends(session_factory)]
GitHubFactory = Annotated[Callable[..., GitHubClient], Depends(github_factory)]
