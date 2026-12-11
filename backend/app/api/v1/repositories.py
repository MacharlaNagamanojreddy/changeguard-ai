from datetime import date

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.analysis import test_analyzer
from app.api.deps import GitHubFactory, SessionFactory
from app.api.v1.views import analysis_summary, latest_analysis, pull_view, repository_view
from app.core.permissions import CurrentUser, Db, audit, get_repository, require_role
from app.integrations.github.client import GitHubError, validate_name
from app.models import Analysis, EvidenceUpload, Incident, PullRequest, Repository
from app.services.github_access import check_visibility, client_for, find_repository
from app.services.queue import enqueue

router = APIRouter(prefix="/repositories", tags=["repositories"])
MAX_REPORT_BYTES = 10 * 1024 * 1024


class Connect(BaseModel):
    organization_id: int
    full_name: str = Field(max_length=300)


class Update(BaseModel):
    critical_paths: list[str] = Field(max_length=50)


class ImportPull(BaseModel):
    number: int = Field(gt=0)


class NewIncident(BaseModel):
    title: str = Field(min_length=1, max_length=300)
    occurred_on: date
    files: list[str] = Field(min_length=1, max_length=100)


def _github(error: GitHubError) -> HTTPException:
    return HTTPException(error.status, str(error))


@router.post("/connect", status_code=201)
def connect(body: Connect, user: CurrentUser, session: Db, github: GitHubFactory) -> dict:
    require_role(session, user, body.organization_id, "admin")
    try:
        validate_name(body.full_name.strip())
        info = find_repository(session, github, body.organization_id, body.full_name.strip())
    except GitHubError as error:
        raise _github(error) from error
    existing = session.scalar(
        select(Repository).where(
            Repository.organization_id == body.organization_id,
            Repository.full_name == info["full_name"],
        )
    )
    if existing:
        raise HTTPException(409, "This repository is already connected.")
    repository = Repository(
        organization_id=body.organization_id,
        github_id=info["id"],
        full_name=info["full_name"],
        critical_paths=[],
    )
    session.add(repository)
    audit(session, body.organization_id, user.id, "repository.connected", name=info["full_name"])
    session.commit()
    return repository_view(repository)


@router.get("")
def list_repositories(organization_id: int, user: CurrentUser, session: Db) -> list[dict]:
    require_role(session, user, organization_id, "viewer")
    query = (
        select(Repository)
        .where(Repository.organization_id == organization_id)
        .order_by(Repository.full_name)
    )
    return [repository_view(r) for r in session.scalars(query)]


@router.get("/{repository_id}")
def show(repository_id: int, user: CurrentUser, session: Db) -> dict:
    return repository_view(get_repository(session, user, repository_id))


@router.patch("/{repository_id}")
def update(repository_id: int, body: Update, user: CurrentUser, session: Db) -> dict:
    repository = get_repository(session, user, repository_id, "admin")
    repository.critical_paths = [p.strip()[:200] for p in body.critical_paths if p.strip()]
    audit(session, repository.organization_id, user.id, "repository.updated",
          name=repository.full_name, critical_paths=repository.critical_paths)  # fmt: skip
    session.commit()
    return repository_view(repository)


@router.delete("/{repository_id}", status_code=204)
def delete(repository_id: int, confirm: str, user: CurrentUser, session: Db) -> None:
    """Remove a repository and everything stored about it."""
    repository = get_repository(session, user, repository_id, "admin")
    if confirm != repository.full_name:
        raise HTTPException(422, "Pass the repository's full name to confirm deletion.")
    audit(session, repository.organization_id, user.id, "repository.deleted",
          name=repository.full_name)  # fmt: skip
    session.delete(repository)
    session.commit()


@router.get("/{repository_id}/pull-requests")
def list_pulls(repository_id: int, user: CurrentUser, session: Db) -> list[dict]:
    get_repository(session, user, repository_id)
    query = (
        select(PullRequest)
        .where(PullRequest.repository_id == repository_id)
        .order_by(PullRequest.number.desc())
        .limit(200)
    )
    return [pull_view(session, p) for p in session.scalars(query)]


def _stored_pull(session: Db, repository_id: int, number: int) -> PullRequest:
    pull = session.scalar(
        select(PullRequest).where(
            PullRequest.repository_id == repository_id, PullRequest.number == number
        )
    )
    if pull is None:
        pull = PullRequest(repository_id=repository_id, number=number, title=f"#{number}")
        session.add(pull)
        session.flush()
    return pull


@router.post("/{repository_id}/pull-requests/sync")
def sync(repository_id: int, user: CurrentUser, session: Db, github: GitHubFactory) -> list[dict]:
    repository = get_repository(session, user, repository_id, "member")
    if repository.github_id is None:
        raise HTTPException(409, "Demo repositories have no GitHub connection.")
    try:
        client, granted = client_for(session, github, repository)
        with client:
            check_visibility(client.repository(repository.full_name), granted)
            pulls = client.open_pulls(repository.full_name)
    except GitHubError as error:
        raise _github(error) from error
    for item in pulls:
        pull = _stored_pull(session, repository.id, item["number"])
        pull.title = item["title"][:500]
        pull.author = (item.get("user") or {}).get("login", "")[:100]
        pull.state = item["state"]
        pull.head_sha = item["head"]["sha"]
    session.commit()
    return list_pulls(repository_id, user, session)


@router.post("/{repository_id}/pull-requests", status_code=202)
def import_pull(
    repository_id: int,
    body: ImportPull,
    tasks: BackgroundTasks,
    user: CurrentUser,
    session: Db,
    factory: SessionFactory,
    github: GitHubFactory,
) -> dict:
    """Analyze a pull request by number."""
    repository = get_repository(session, user, repository_id, "member")
    if repository.github_id is None:
        raise HTTPException(409, "Demo repositories have no GitHub connection.")
    pull = _stored_pull(session, repository.id, body.number)
    current = latest_analysis(session, pull.id)
    if current and current.status in ("queued", "running"):
        session.commit()
        return analysis_summary(current)
    analysis = Analysis(pull_request_id=pull.id, status="queued")
    session.add(analysis)
    audit(session, repository.organization_id, user.id, "analysis.started",
          repository=repository.full_name, number=body.number)  # fmt: skip
    session.commit()
    enqueue(tasks, session, analysis.id, factory, github)
    return analysis_summary(analysis)


@router.post("/{repository_id}/evidence", status_code=201)
def upload_evidence(
    repository_id: int,
    user: CurrentUser,
    session: Db,
    file: UploadFile,
    kind: str = Form(pattern="^(coverage|junit)$"),
    commit_sha: str = Form(pattern="^[0-9a-fA-F]{7,64}$"),
) -> dict:
    repository = get_repository(session, user, repository_id, "member")
    content = file.file.read(MAX_REPORT_BYTES + 1)
    if len(content) > MAX_REPORT_BYTES:
        raise HTTPException(413, "Reports are limited to 10 MB.")
    try:
        if kind == "coverage":
            data = test_analyzer.parse_coverage(content)
            summary = {"files": len(data)}
        else:
            data = test_analyzer.parse_junit(content)
            summary = {"tests": data["total"], "failed": len(data["failed"])}
    except test_analyzer.EvidenceError as error:
        raise HTTPException(422, str(error)) from error
    session.add(
        EvidenceUpload(
            repository_id=repository.id, commit_sha=commit_sha.lower(), kind=kind, data=data
        )
    )
    audit(session, repository.organization_id, user.id, "evidence.uploaded",
          repository=repository.full_name, kind=kind, commit=commit_sha[:12])  # fmt: skip
    session.commit()
    return {"kind": kind, "commit_sha": commit_sha.lower(), **summary}


def _incident_view(incident: Incident) -> dict:
    return {
        "id": incident.id,
        "title": incident.title,
        "occurred_on": incident.occurred_on,
        "files": incident.files,
    }


@router.get("/{repository_id}/incidents")
def list_incidents(repository_id: int, user: CurrentUser, session: Db) -> list[dict]:
    get_repository(session, user, repository_id)
    query = (
        select(Incident)
        .where(Incident.repository_id == repository_id)
        .order_by(Incident.occurred_on.desc())
    )
    return [_incident_view(i) for i in session.scalars(query)]


@router.post("/{repository_id}/incidents", status_code=201)
def add_incident(repository_id: int, body: NewIncident, user: CurrentUser, session: Db) -> dict:
    repository = get_repository(session, user, repository_id, "member")
    incident = Incident(repository_id=repository.id, **body.model_dump())
    session.add(incident)
    audit(session, repository.organization_id, user.id, "incident.recorded",
          repository=repository.full_name, title=body.title)  # fmt: skip
    session.commit()
    return _incident_view(incident)
