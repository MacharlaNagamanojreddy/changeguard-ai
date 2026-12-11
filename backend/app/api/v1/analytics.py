from collections import Counter

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.v1.views import analysis_summary
from app.core.permissions import CurrentUser, Db, require_role
from app.models import Analysis, PullRequest, Repository

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/overview")
def overview(organization_id: int, user: CurrentUser, session: Db) -> dict:
    require_role(session, user, organization_id, "viewer")
    repositories = session.scalar(
        select(func.count())
        .select_from(Repository)
        .where(Repository.organization_id == organization_id)
    )
    rows = session.execute(
        select(Analysis, PullRequest, Repository.full_name)
        .join(PullRequest, PullRequest.id == Analysis.pull_request_id)
        .join(Repository, Repository.id == PullRequest.repository_id)
        .where(Repository.organization_id == organization_id)
        .order_by(Analysis.id.desc())
    ).all()
    latest: dict[int, tuple] = {}
    for analysis, pull, name in rows:  # newest first: keep one per pull request
        if analysis.status == "completed":
            latest.setdefault(pull.id, (analysis, pull, name))

    analyses = [a for a, _, _ in latest.values()]
    categories = Counter(a.category or "Unscored" for a in analyses)
    readiness = Counter(a.readiness for a in analyses)
    labelled = [a for a in analyses if a.outcome]
    return {
        "repositories": repositories,
        "analyzed_pull_requests": len(analyses),
        "high_risk": categories["High"] + categories["Critical"],
        "open_warnings": sum(len(a.report["readiness"]["warnings"]) for a in analyses),
        "categories": {
            k: categories[k] for k in ("Low", "Moderate", "High", "Critical", "Unscored")
        },
        "readiness": dict(readiness),
        "outcomes": {
            "recorded": len(labelled),
            "regressions": sum(a.outcome == "regression" for a in labelled),
            "regressions_rated_high": sum(
                a.outcome == "regression" and a.category in ("High", "Critical") for a in labelled
            ),
        },
        "recent": [
            {**analysis_summary(a), "number": p.number, "title": p.title, "repository": name}
            for a, p, name in list(latest.values())[:10]
        ],
    }
