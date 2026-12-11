# HTTP API

Base path `/api/v1`. Interactive schema: `http://localhost:8000/docs`.

Sign in with `POST /auth/login`, which sets an HttpOnly session cookie (the same token also works
as `Authorization: Bearer`). Every request other than GET needs the header `x-changeguard-csrf: 1`
and a `Content-Length`. Records belonging to another organization answer 404.

Roles, lowest first: viewer, member, admin, owner.

| Method and path | Role | Notes |
|---|---|---|
| GET `/health/live`, `/health/ready` | none | `ready` also checks the database |
| POST `/auth/register` | none | `email`, `password` (10+), `organization_name` |
| POST `/auth/login`, `/auth/logout` | none | login is rate limited |
| GET `/auth/me`, `/organizations` | signed in | |
| GET `/organizations/{id}/members` | viewer | |
| POST `/organizations/{id}/members` | admin | `email` of a registered user, `role`; only owners change owners |
| DELETE `/organizations/{id}/members/{user_id}` | admin | the last owner cannot be removed |
| GET `/audit-logs?organization_id=` | admin | |
| GET `/repositories?organization_id=`, `/repositories/{id}` | viewer | |
| POST `/repositories/connect` | admin | `organization_id`, `full_name` |
| PATCH `/repositories/{id}` | admin | `critical_paths` |
| DELETE `/repositories/{id}?confirm=owner/name` | admin | |
| GET `/repositories/{id}/pull-requests` | viewer | |
| POST `/repositories/{id}/pull-requests` | member | `number`; queues an analysis |
| POST `/repositories/{id}/pull-requests/sync` | member | fetches open pull requests |
| POST `/repositories/{id}/evidence` | member | multipart `file`, `kind` (`coverage` or `junit`), `commit_sha`; 10 MB |
| GET, POST `/repositories/{id}/incidents` | viewer, member | `title`, `occurred_on`, `files` |
| GET `/pull-requests/{id}` | viewer | |
| POST `/pull-requests/{id}/analyze` | member | |
| GET `/analyses/{id}` and `/risk-factors`, `/dependencies`, `/recommendations` | viewer | poll `status` |
| POST `/analyses/{id}/explain` | member | needs `LLM_PROVIDER` |
| POST `/analyses/{id}/outcome` | member | `regression`, `no_regression` or `null` |
| GET `/analyses/{id}/comment` | viewer | Markdown preview |
| POST `/analyses/{id}/comment` | admin | `{"confirm": true}`; publishes on GitHub |
| GET `/analytics/overview?organization_id=` | viewer | |
| POST `/webhooks/github` | HMAC | `pull_request` events |
| GET `/github/status?organization_id=` | viewer | what GitHub access exists |
| GET `/github/install?organization_id=` | admin | address that starts the GitHub App sign-in |
| GET `/github/callback` | admin | GitHub returns here with `code`, `installation_id`, `state` |

## Command line

```bash
uv run python -m app.cli local /path/to/repo main my-branch --coverage coverage.xml
```

```bash
uv run python -m app.cli github owner/repository 123
```
