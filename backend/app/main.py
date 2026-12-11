import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.v1 import (
    analyses,
    analytics,
    auth,
    github,
    health,
    organizations,
    repositories,
    webhooks,
)
from app.config import get_settings
from app.core.logging import protect
from app.core.tracing import setup_tracing
from app.db.session import get_engine
from app.services.analysis_service import fail_interrupted

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("changeguard")


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        # Queued work survives a restart when a worker runs it, not when this process does.
        if get_settings().task_queue != "celery":
            with Session(get_engine()) as session:
                fail_interrupted(session)
    except SQLAlchemyError:
        logger.warning("Database not ready; /api/v1/health/ready will report it.")
    yield


app = FastAPI(title="ChangeGuard AI", version="1.0.0", lifespan=lifespan)
app.middleware("http")(protect)
for module in (
    health, auth, organizations, github, repositories, analyses, analytics, webhooks
):  # fmt: skip
    app.include_router(module.router, prefix="/api/v1")
setup_tracing("changeguard-api", app)
