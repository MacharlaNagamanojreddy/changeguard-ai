# Deployment and demo

**Status:** the container images and compose file have been run on one Apple Silicon Mac, with the
browser tests passing against them. Nothing has been deployed to a server or cloud service.

## One machine, with Docker

```bash
cp .env.example .env
```

```bash
docker compose up --build
```

Open http://localhost:3000. This starts PostgreSQL, Redis, the API, a Celery worker and the web app.

## Optional parts

**Queue.** `TASK_QUEUE=inline` (the default outside Docker) runs analyses inside the API.
`TASK_QUEUE=celery` sends them through `REDIS_URL` to a worker:

```bash
(cd backend && uv run celery -A app.worker worker --concurrency 2)
```

**Tracing.** `OTEL_EXPORTER=console` prints spans; `otlp` sends them to `OTEL_ENDPOINT` over HTTP.
Spans carry ids, counts and timings.

**GitHub App.** Register an app under GitHub, Settings, Developer settings:

1. Callback URL: `<web address>/api/v1/github/callback`.
2. Tick "Request user authorization (OAuth) during installation".
3. Repository permissions: Contents read, Pull requests read (write to post comments).
4. For automatic analysis, set the webhook URL to `<web address>/api/v1/webhooks/github`, a secret,
   and subscribe to "Pull request".
5. Create a private key and a client secret.

Then set `GITHUB_APP_ID`, `GITHUB_APP_SLUG`, `GITHUB_APP_CLIENT_ID`, `GITHUB_APP_CLIENT_SECRET` and
`GITHUB_APP_PRIVATE_KEY_PATH` (with Docker, `GITHUB_APP_PRIVATE_KEY` holding the key itself). An
organization admin then links it under Settings in the app.

## Before putting it on a network

1. Serve over HTTPS through a reverse proxy and set `APP_ENV=production`.
2. Use a managed PostgreSQL with backups, and a real password.
3. Set `ALLOW_SIGNUP=false` after creating accounts.
4. Keep the API private; only the web app needs to reach it. For webhooks, expose just
   `/api/v1/webhooks/github`.
5. Run one API instance: the rate limiter lives in its memory, and with the inline queue so do
   running analyses. Several instances need `TASK_QUEUE=celery` and a shared limiter first.
6. Read the gaps in [security.md](security.md).

`API_URL` is fixed when the web image is built.

## Demo (about five minutes)

Load the sample data (development only; it prints nothing secret):

```bash
(cd backend && uv run python -m app.demo.seed)
```

The demo sign-in is defined at the top of `backend/app/demo/seed.py`.

1. **Overview:** six pull requests with different risk and readiness.
2. **"Allow service accounts in token verification":** changed function, impact graph, two
   uncovered lines, past fixes, recommendations. Follow an evidence tag to its record.
3. **"Round amounts half-up":** a small change that is *Not ready* because a related test failed.
4. **"Add coupon to order creation":** missing evidence gives a provisional score and a range.
5. **Preview the GitHub comment.** Nothing is posted until confirmed.
6. Optionally connect a public repository and analyze a real pull request.
