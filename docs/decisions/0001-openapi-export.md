# 0001: How OpenAPI is exported and committed

Status: accepted for M0. Owner: backend.

The backend code is the source of the contract. `backend/app/export_openapi.py` builds the app with no real dependencies, takes FastAPI's OpenAPI document and writes it to `contracts/openapi.yaml`.

```text
cd backend
uv run python -m app.export_openapi           # write the file
uv run python -m app.export_openapi --check   # exit 1 if the committed file is stale
```

The file is committed. Three checks keep it honest. A backend test compares the committed file with the generated one. The `contracts` CI job runs `--check` and says so in its name. The Android CI job will regenerate its client from the committed file.

Choices that matter to the generated Android client:

- Operation ids are the Python function names (`register`, `login`, `create_meeting`), not FastAPI's default `register_auth_register_post`. The client generator turns them into method names.
- FastAPI documents validation errors as `422` with its own body. The contract says `400` with the standard error shape, so the exporter replaces the `422` entries and drops FastAPI's `HTTPValidationError` schemas.
- Output is deterministic (no sorting, fixed width) so a diff shows only real changes.

Stub routes in `backend/app/meetings/routes.py` return the matching file from `contracts/examples/`. The auth routes were stubs in M0 and are real since M1, with the same paths and models. Their example files now document the responses, and a test checks that each one decodes with the route's model. A test fails if an example file is not used by a stub or that check.

Open question for the Android developer: `POST /auth/refresh` returns `{"tokens": {...}}`, wrapped the same way as register and login. `docs/contracts.md` only says "new tokens", so this is the reading chosen here. Say so in review if you want the bare object.
