# backend

The FastAPI backend. Owner: @beherarajesh90. Layout and rules are in [docs/architecture/backend.md](../docs/architecture/backend.md) and [docs/backend-guide.md](../docs/backend-guide.md). API shapes are in [docs/contracts.md](../docs/contracts.md).

State today (milestone M0): `/health`, `/ready`, and stub routes for auth and meetings that return the files in `contracts/examples/`. Real auth arrives in M1.

## Run it

From the repo root, once:

```text
uv sync --all-packages
cp infra/compose/.env.example infra/compose/.env
cd infra/compose && docker compose up -d
```

Then, from `backend/`, start the server on any free port. Settings are read from `infra/compose/.env` automatically, and real environment variables win over it:

```text
uv run uvicorn app.main:create_app --factory --reload --port 8090
```

Secrets have no defaults, so the app refuses to start without `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, `JWT_SECRET` and `INTERNAL_SERVICE_TOKEN`. Open `http://localhost:8090/docs` for the generated API page.

## Check your work

From the repo root:

```text
uv run pytest
uv run ruff check . && uv run ruff format --check .
uv run mypy backend
```

## Change the API

Edit the Pydantic models or routes, update the matching file in `contracts/examples/`, then run `uv run python -m app.export_openapi` from `backend/` and commit `contracts/openapi.yaml` in the same pull request. See [docs/decisions/0001-openapi-export.md](../docs/decisions/0001-openapi-export.md).
