import json

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from sqlalchemy import select

from app.api.deps import GitHubFactory, SessionFactory
from app.api.v1.views import latest_analysis
from app.config import get_settings
from app.core.permissions import Db, audit
from app.integrations.github.webhooks import ANALYZED_ACTIONS, signature_is_valid
from app.models import Analysis, PullRequest, Repository
from app.services.queue import enqueue

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/github", status_code=202)
async def github_webhook(
    request: Request,
    tasks: BackgroundTasks,
    session: Db,
    factory: SessionFactory,
    github: GitHubFactory,
) -> dict:
    secret = get_settings().github_webhook_secret
    if not secret:
        raise HTTPException(503, "Webhooks are not configured (GITHUB_WEBHOOK_SECRET).")
    body = await request.body()
    if not signature_is_valid(secret, body, request.headers.get("x-hub-signature-256")):
        raise HTTPException(401, "Invalid signature.")
    if request.headers.get("x-github-event") != "pull_request":
        return {"queued": 0}
    try:
        event = json.loads(body)
        action, number = event["action"], int(event["number"])
        github_id = int(event["repository"]["id"])
    except (ValueError, KeyError, TypeError) as error:
        raise HTTPException(422, "Unexpected payload.") from error
    if action not in ANALYZED_ACTIONS:
        return {"queued": 0}

    queued = []
    # Several organizations may have connected the same repository.
    for repository in session.scalars(
        select(Repository).where(Repository.github_id == github_id)
    ).all():
        pull = session.scalar(
            select(PullRequest).where(
                PullRequest.repository_id == repository.id, PullRequest.number == number
            )
        )
        if pull is None:
            pull = PullRequest(repository_id=repository.id, number=number, title=f"#{number}")
            session.add(pull)
            session.flush()
        current = latest_analysis(session, pull.id)
        if current and current.status == "queued":
            continue  # it will read the newest commit when it starts
        analysis = Analysis(pull_request_id=pull.id, status="queued")
        session.add(analysis)
        session.flush()
        audit(session, repository.organization_id, None, "analysis.webhook", number=number)
        queued.append(analysis.id)
    session.commit()
    for analysis_id in queued:
        enqueue(tasks, session, analysis_id, factory, github)
    return {"queued": len(queued)}
