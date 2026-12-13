<div align="center">

# ChangeGuard AI

**Analyzes a pull request and reports what it affects, what is untested and how risky it is, with the evidence for each finding.**

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-000000?style=flat-square&logo=nextdotjs&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-16-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?style=flat-square&logo=docker&logoColor=white)
![Tests](https://img.shields.io/badge/backend%20tests-76%20passed-2ea44f?style=flat-square)

[Features](#features) · [How it works](#how-it-works) · [Docker](#run-it-with-docker) · [Without Docker](#run-it-without-docker) · [Checks](#checks) · [Layout](#layout)

</div>

> **Status:** the planned features work on one machine, natively and in Docker. It has not been
> deployed to a server, the GitHub App sign-in has only been tested against a fake GitHub, and the
> score weights are not validated against real outcomes.

## Results at a glance

| Check | Result |
|---|---|
| Backend tests (`uv run pytest`) | **76 passed** in about 22 s |
| Python lint (`ruff check`) | All checks passed |
| Frontend lint and production build | Both pass |
| Browser (Playwright) tests | Not run for this summary. They need the demo data loaded, see [Checks](#checks) |

These are from a run on the author's Mac.

## Features

* Reads GitHub pull requests (GitHub App, token or webhook) or a local Git repository.
* Finds changed Python, JavaScript and TypeScript symbols and what imports them.
* Uses uploaded coverage and JUnit reports, commit history and recorded incidents.
* Scores risk deterministically; missing evidence is shown as missing.
* Explains with a template or a local Ollama model, checked against the evidence.
* Shows the affected files as a 3D graph, with a 2D view of the same data.
* Optional Redis and Celery worker, and OpenTelemetry tracing.
* Machine learning was evaluated and is [not used](docs/ml-evaluation.md).

## How it works

```mermaid
flowchart LR
    G["GitHub PR<br/>(App, token or webhook)"] --> B
    L["Local Git repository"] --> B
    B["FastAPI backend<br/>changed symbols and importers"] --> S["Deterministic<br/>risk score"]
    E["Evidence<br/>coverage, JUnit, history, incidents"] --> S
    S --> X["Explanation<br/>template or local Ollama,<br/>checked against evidence"]
    S --> U["Next.js UI<br/>3D and 2D impact graph"]
    X --> U
```

## Run it with Docker

```bash
docker compose up --build
```

Then open http://localhost:3000. For sample data:

```bash
docker compose exec backend python -m app.demo.seed
```

The demo sign-in is at the top of `backend/app/demo/seed.py`.

## Run it without Docker

Needs Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node.js 22+ and PostgreSQL 16.

One-time setup, from this folder:

```bash
brew services start postgresql@16
```

```bash
createdb changeguard
```

```bash
cp .env.example .env
```

```bash
(cd backend && uv sync && uv run alembic upgrade head)
```

```bash
(cd frontend && npm install)
```

Then run each in its own terminal:

```bash
(cd backend && uv run uvicorn app.main:app --reload)
```

```bash
(cd frontend && npm run dev)
```

Open http://localhost:3000. API docs are at http://localhost:8000/docs.

## Checks

```bash
(cd backend && uv run pytest && uv run ruff check --config pyproject.toml . ../ml)
```

```bash
(cd frontend && npm run lint && npm run build)
```

Browser tests need the demo data loaded:

```bash
(cd frontend && npx playwright install chromium && npm run test:e2e)
```

## Layout

| Path | Contents |
|---|---|
| `backend/` | FastAPI app, database models, migrations, tests |
| `frontend/` | Next.js web app |
| `ml/` | Dataset builder, evaluation and results |
| `docs/` | [Requirements](docs/requirements.md), [architecture](docs/architecture.md), [risk scoring](docs/risk-scoring.md), [API](docs/api.md), [security](docs/security.md), [deployment and demo](docs/deployment.md), [ML evaluation](docs/ml-evaluation.md) |

## License

Released under the [MIT License](LICENSE). Copyright (c) 2026 Macharla Naga Manoj Reddy.
