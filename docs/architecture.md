# Architecture

## Pipeline

```
GitHub -> fetch PR + diff -> parse symbols -> dependency graph
       -> test evidence -> risk engine -> LLM explanation -> report
```

Each stage writes structured records that later stages read. Reports are
snapshots tied to a commit SHA, so they do not change when the code changes.

## Components

| Component | Choice | Introduced |
|---|---|---|
| API | FastAPI | Phase 1 |
| Database | PostgreSQL, SQLAlchemy, Alembic | Phase 1 |
| Web | Next.js, TypeScript, Tailwind | Phase 1 |
| GitHub access | GitHub App per organization, or a server token | Phase 2 |
| Parsing | Python `ast`, then Tree-sitter | Phase 3 |
| Graph | NetworkX | Phase 4 |
| Queue | In-process by default; Redis + Celery optional | Phase 9 |
| Tracing | OpenTelemetry, optional | Phase 10 |
| LLM | Provider interface, Ollama first | Phase 7 |

## Development on an 8 GB Mac

- Run PostgreSQL natively. Docker is optional (`docker-compose.yml`).
- Redis is only needed with `TASK_QUEUE=celery`.
- Run Ollama only while working on explanations, with a small model (about 3B).

## What was built differently

- Analyses run as FastAPI background tasks unless the Celery queue is switched on (Docker does).
- A single server token still works for public repositories without registering a GitHub App.
- The web app proxies `/api` to the backend, so the browser sees one origin.
