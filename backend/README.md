# backend

The FastAPI backend. Owner: @beherarajesh90. Layout and rules are in [docs/architecture/backend.md](../docs/architecture/backend.md) and [docs/backend-guide.md](../docs/backend-guide.md). API shapes are in [docs/contracts.md](../docs/contracts.md).

State today (milestone M1): `/health`, `/ready`, and real accounts: register, login, refresh, logout and `GET /me`, on PostgreSQL with Alembic migrations. The meetings routes are still stubs that return the files in `contracts/examples/`, until M2.

## Run it

From the repo root, once:

```text
uv sync --all-packages
cp infra/compose/.env.example infra/compose/.env
cd infra/compose && docker compose up -d
```

Then, from `backend/`, create the tables and start the server on any free port. Settings are read from `infra/compose/.env` automatically, and real environment variables win over it:

```text
uv run alembic upgrade head
uv run uvicorn app.main:create_app --factory --reload --port 8090
```

Add `--host 0.0.0.0` when a phone on your network needs to reach it, and allow the port in the Windows firewall. The server reads `.env` once at startup, so restart it after editing that file.

To run it without Python, from `infra/compose`: `docker compose --profile backend up -d --build`. It applies the migrations itself and listens on port 8000.

Secrets have no defaults, so the app refuses to start without `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `JWT_SECRET` and `INTERNAL_SERVICE_TOKEN`. Open `http://localhost:8090/docs` for the generated API page.

## Check your work

The API tests need PostgreSQL. Start it with `docker compose up -d postgres` in `infra/compose`. The tests create and migrate their own `quorum_test` database and never touch `quorum`. See [decision 0004](../docs/decisions/0004-auth-tokens-and-limits.md).

From the repo root:

```text
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy backend
```

## Change the API

Edit the Pydantic models or routes, update the matching file in `contracts/examples/`, then run `uv run python -m app.export_openapi` from `backend/` and commit `contracts/openapi.yaml` in the same pull request. See [docs/decisions/0001-openapi-export.md](../docs/decisions/0001-openapi-export.md).
