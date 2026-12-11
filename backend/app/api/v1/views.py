"""JSON shapes shared by several routers."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Analysis, PullRequest, Repository


def repository_view(repository: Repository) -> dict:
    return {
        "id": repository.id,
        "organization_id": repository.organization_id,
        "full_name": repository.full_name,
        "is_demo": repository.github_id is None,
        "critical_paths": repository.critical_paths,
    }


def analysis_summary(analysis: Analysis | None) -> dict | None:
    if analysis is None:
        return None
    return {
        "id": analysis.id,
        "status": analysis.status,
        "error": analysis.error,
        "score": analysis.score,
        "category": analysis.category,
        "determined": bool(analysis.report and analysis.report["score"]["determined"]),
        "readiness": analysis.readiness,
        "outcome": analysis.outcome,
        "head_sha": analysis.report["head_sha"] if analysis.report else None,
        "created_at": analysis.created_at,
    }


def latest_analysis(session: Session, pull_id: int) -> Analysis | None:
    return session.scalar(
        select(Analysis).where(Analysis.pull_request_id == pull_id).order_by(Analysis.id.desc())
    )


def pull_view(session: Session, pull: PullRequest) -> dict:
    return {
        "id": pull.id,
        "repository_id": pull.repository_id,
        "number": pull.number,
        "title": pull.title,
        "author": pull.author,
        "state": pull.state,
        "analysis": analysis_summary(latest_analysis(session, pull.id)),
    }
