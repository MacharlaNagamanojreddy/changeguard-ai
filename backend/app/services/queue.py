"""Send a queued analysis to whatever runs it."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import BackgroundTasks
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import Analysis
from app.services.analysis_service import run_analysis

logger = logging.getLogger(__name__)


def enqueue(
    tasks: BackgroundTasks,
    session: Session,
    analysis_id: int,
    session_factory: Callable,
    github_factory: Callable,
) -> None:
    if get_settings().task_queue != "celery":
        tasks.add_task(run_analysis, analysis_id, session_factory, github_factory)
        return
    from app.worker import analyze_task  # imported late: it needs a broker address

    try:
        analyze_task.apply_async((analysis_id,), retry=True, retry_policy={"max_retries": 2})
    except Exception:
        logger.exception("Could not queue analysis %s", analysis_id)
        analysis = session.get(Analysis, analysis_id)
        analysis.status = "failed"
        analysis.error = "The task queue is unavailable. Try again."
        analysis.finished_at = datetime.now(UTC)
        session.commit()
