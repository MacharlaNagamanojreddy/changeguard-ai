"""Run one queued analysis and store the snapshot."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.ai.explanation import explain
from app.ai.llm_provider import LLMProvider, OllamaProvider
from app.analysis.pipeline import analyze
from app.analysis.types import ChangeSet
from app.config import get_settings
from app.core.tracing import tracer
from app.integrations.github.client import GitHubClient, GitHubError, fetch_change_set
from app.models import Analysis, EvidenceUpload, Incident, PullRequest, Repository
from app.services.github_access import check_visibility, client_for

logger = logging.getLogger(__name__)


def llm_provider() -> LLMProvider | None:
    settings = get_settings()
    if settings.llm_provider != "ollama":
        return None
    return OllamaProvider(settings.ollama_url, settings.ollama_model)


def store_report(session: Session, analysis: Analysis, change: ChangeSet, provider=None) -> None:
    """Analyze a change with the evidence on file for its head commit."""
    pull = session.get(PullRequest, analysis.pull_request_id)
    repository = session.get(Repository, pull.repository_id)

    uploads: dict[str, dict] = {}
    query = (
        select(EvidenceUpload)
        .where(EvidenceUpload.repository_id == repository.id)
        .order_by(EvidenceUpload.id)
    )
    for upload in session.scalars(query):
        if change.head_sha.startswith(upload.commit_sha):
            uploads[upload.kind] = upload.data  # the newest upload wins
    incidents = [
        {"id": i.id, "title": i.title, "files": i.files}
        for i in session.scalars(
            select(Incident).where(Incident.repository_id == repository.id).order_by(Incident.id)
        )
    ]
    with tracer.start_as_current_span("analysis.report") as span:
        span.set_attribute("analysis.changed_files", len(change.files))
        report = analyze(
            change,
            coverage=uploads.get("coverage"),
            junit=uploads.get("junit"),
            incidents=incidents,
            critical_paths=repository.critical_paths,
        )
    pull.title = change.title[:500]
    pull.author = change.author[:100]
    pull.state = change.state[:20]
    pull.head_sha = change.head_sha
    analysis.report = report
    with tracer.start_as_current_span("analysis.explain"):
        analysis.explanation = explain(report, provider)
    analysis.score = report["score"]["estimate"]
    analysis.category = report["score"]["category"]
    analysis.readiness = report["readiness"]["status"]
    analysis.status = "completed"
    analysis.finished_at = datetime.now(UTC)


def run_analysis(
    analysis_id: int,
    session_factory: Callable[[], Session],
    github_factory: Callable[..., GitHubClient],
    resume: bool = False,
) -> None:
    """Run a queued analysis. `resume` also takes one that a dead worker left running."""
    waiting = ("queued", "running") if resume else ("queued",)
    with (
        tracer.start_as_current_span("analysis.run", attributes={"analysis.id": analysis_id}),
        session_factory() as session,
    ):
        analysis = session.get(Analysis, analysis_id)
        if analysis is None or analysis.status not in waiting:
            return
        analysis.status = "running"
        session.commit()
        try:
            pull = session.get(PullRequest, analysis.pull_request_id)
            repository = session.get(Repository, pull.repository_id)
            with tracer.start_as_current_span("analysis.fetch"):
                client, granted = client_for(session, github_factory, repository)
                with client:
                    check_visibility(client.repository(repository.full_name), granted)
                    change = fetch_change_set(client, repository.full_name, pull.number)
            store_report(session, analysis, change, llm_provider())
            session.commit()
        except Exception as error:
            session.rollback()
            logger.exception("Analysis %s failed", analysis_id)
            analysis = session.get(Analysis, analysis_id)
            analysis.status = "failed"
            analysis.error = (
                str(error)
                if isinstance(error, GitHubError)
                else "The analysis failed unexpectedly. See the server log."
            )
            analysis.finished_at = datetime.now(UTC)
            session.commit()


def fail_interrupted(session: Session) -> None:
    """Background tasks do not survive a restart: do not leave them spinning."""
    session.execute(
        update(Analysis)
        .where(Analysis.status.in_(["queued", "running"]))
        .values(status="failed", error="Interrupted by a server restart. Run it again.")
    )
    session.commit()
