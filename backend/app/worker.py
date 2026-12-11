"""Celery worker for analyses, used when TASK_QUEUE=celery.

celery -A app.worker worker --concurrency 2
"""

from celery import Celery
from celery.signals import worker_process_init

from app.api.deps import app_auth, github_factory, session_factory
from app.config import get_settings
from app.core.tracing import setup_tracing
from app.services.analysis_service import run_analysis

celery = Celery("changeguard", broker=get_settings().redis_url)
celery.conf.update(
    task_acks_late=True,  # a task is redelivered if the worker dies while running it
    worker_prefetch_multiplier=1,
    task_time_limit=900,
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
)


@worker_process_init.connect
def _tracing(**_):
    setup_tracing("changeguard-worker")


@celery.task(name="changeguard.analyze")
def analyze_task(analysis_id: int) -> None:
    run_analysis(analysis_id, session_factory(), github_factory(app_auth()), resume=True)
