FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /usr/local/bin/uv
# git: used to build the demo repository and to analyze local checkouts.
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev
COPY alembic.ini ./
COPY app ./app
COPY migrations ./migrations
RUN useradd --system --uid 10001 changeguard
USER changeguard
ENV PATH="/srv/.venv/bin:$PATH"
EXPOSE 8000
# Migrations run on start. With several instances, run them once as a release step instead.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
