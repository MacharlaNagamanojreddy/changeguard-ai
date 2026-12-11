from typing import Literal

from fastapi import APIRouter, BackgroundTasks, HTTPException
from pydantic import BaseModel

from app.ai.explanation import explain
from app.ai.report import to_markdown
from app.api.deps import GitHubFactory, SessionFactory
from app.api.v1.repositories import ImportPull, import_pull
from app.api.v1.views import analysis_summary, pull_view, repository_view
from app.core.permissions import CurrentUser, Db, audit, get_analysis, get_pull_request
from app.integrations.github.client import GitHubError
from app.services.analysis_service import llm_provider
from app.services.github_access import check_visibility, client_for

router = APIRouter(tags=["analyses"])


class Outcome(BaseModel):
    outcome: Literal["regression", "no_regression"] | None


class PostComment(BaseModel):
    confirm: bool = False


@router.get("/pull-requests/{pull_id}")
def show_pull(pull_id: int, user: CurrentUser, session: Db) -> dict:
    pull, repository = get_pull_request(session, user, pull_id)
    return {**pull_view(session, pull), "repository": repository_view(repository)}


@router.post("/pull-requests/{pull_id}/analyze", status_code=202)
def analyze_pull(
    pull_id: int,
    tasks: BackgroundTasks,
    user: CurrentUser,
    session: Db,
    factory: SessionFactory,
    github: GitHubFactory,
) -> dict:
    pull, repository = get_pull_request(session, user, pull_id, "member")
    return import_pull(
        repository.id, ImportPull(number=pull.number), tasks, user, session, factory, github
    )


def _completed(session: Db, user: CurrentUser, analysis_id: int, minimum="viewer"):
    analysis, pull, repository = get_analysis(session, user, analysis_id, minimum)
    if analysis.status != "completed":
        raise HTTPException(409, "The analysis has not completed.")
    return analysis, pull, repository


@router.get("/analyses/{analysis_id}")
def show(analysis_id: int, user: CurrentUser, session: Db) -> dict:
    analysis, pull, repository = get_analysis(session, user, analysis_id)
    return {
        **analysis_summary(analysis),
        "pull_request": {"id": pull.id, "number": pull.number, "title": pull.title},
        "repository": repository_view(repository),
        "report": analysis.report,
        "explanation": analysis.explanation,
        "model_configured": llm_provider() is not None,
    }


@router.get("/analyses/{analysis_id}/risk-factors")
def risk_factors(analysis_id: int, user: CurrentUser, session: Db) -> dict:
    report = _completed(session, user, analysis_id)[0].report
    return {key: report[key] for key in ("score", "factors", "evidence", "missing_evidence")}


@router.get("/analyses/{analysis_id}/dependencies")
def dependencies(analysis_id: int, user: CurrentUser, session: Db) -> dict:
    return _completed(session, user, analysis_id)[0].report["impact"]


@router.get("/analyses/{analysis_id}/recommendations")
def recommendations(analysis_id: int, user: CurrentUser, session: Db) -> list[dict]:
    return _completed(session, user, analysis_id)[0].report["recommendations"]


@router.post("/analyses/{analysis_id}/explain")
def re_explain(analysis_id: int, user: CurrentUser, session: Db) -> dict:
    """Ask the configured model again. The report and score do not change."""
    analysis, _, repository = _completed(session, user, analysis_id, "member")
    provider = llm_provider()
    if provider is None:
        raise HTTPException(409, "No language model is configured (LLM_PROVIDER).")
    analysis.explanation = explain(analysis.report, provider)
    audit(session, repository.organization_id, user.id, "analysis.explained", id=analysis.id)
    session.commit()
    return analysis.explanation


@router.post("/analyses/{analysis_id}/outcome")
def record_outcome(analysis_id: int, body: Outcome, user: CurrentUser, session: Db) -> dict:
    analysis, _, repository = _completed(session, user, analysis_id, "member")
    analysis.outcome = body.outcome
    audit(session, repository.organization_id, user.id, "analysis.outcome",
          id=analysis.id, outcome=body.outcome)  # fmt: skip
    session.commit()
    return analysis_summary(analysis)


@router.get("/analyses/{analysis_id}/comment")
def preview_comment(analysis_id: int, user: CurrentUser, session: Db) -> dict:
    analysis = _completed(session, user, analysis_id)[0]
    return {"markdown": to_markdown(analysis.report, analysis.explanation)}


@router.post("/analyses/{analysis_id}/comment", status_code=201)
def post_comment(
    analysis_id: int, body: PostComment, user: CurrentUser, session: Db, github: GitHubFactory
) -> dict:
    """Publish the report on the pull request. Needs an explicit confirmation."""
    analysis, pull, repository = _completed(session, user, analysis_id, "admin")
    if not body.confirm:
        raise HTTPException(422, "Set confirm=true to publish this on GitHub.")
    if repository.github_id is None:
        raise HTTPException(409, "Demo repositories have no GitHub connection.")
    try:
        client, granted = client_for(session, github, repository)
        with client:
            if not client.has_token:
                raise HTTPException(409, "Posting needs a token with comment permission.")
            check_visibility(client.repository(repository.full_name), granted)
            url = client.post_comment(
                repository.full_name, pull.number,
                to_markdown(analysis.report, analysis.explanation),
            )  # fmt: skip
    except GitHubError as error:
        raise HTTPException(error.status, str(error)) from error
    audit(session, repository.organization_id, user.id, "comment.posted", url=url)
    session.commit()
    return {"url": url}
