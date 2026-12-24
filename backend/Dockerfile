# Build from the repo root, because the uv workspace and contracts/ sit above backend/:
#   docker build -f backend/Dockerfile -t quorum-backend .
# docker compose does this for you (infra/compose, profile "backend").
FROM python:3.12-slim-bookworm

COPY --from=ghcr.io/astral-sh/uv:0.12.3 /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Dependencies first, so editing app code does not reinstall them.
COPY pyproject.toml uv.lock ./
COPY backend/pyproject.toml backend/pyproject.toml
COPY agents/pyproject.toml agents/pyproject.toml
COPY common/pyproject.toml common/pyproject.toml
RUN mkdir -p backend/app agents/quorum_agents common/quorum_common \
    && touch backend/app/__init__.py agents/quorum_agents/__init__.py common/quorum_common/__init__.py \
    && uv sync --frozen --no-dev --package quorum-backend --no-install-workspace

# The code. contracts/examples is read by the meetings stubs until M2 replaces them.
COPY backend backend
COPY common common
COPY agents agents
COPY contracts contracts
RUN uv sync --frozen --no-dev --package quorum-backend

RUN useradd --system --uid 10001 --no-create-home quorum
USER quorum

WORKDIR /app/backend
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=20s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=2)"]

# Apply migrations, then serve. The app writes its own JSON access line, so uvicorn's is off.
# Fine for one instance. With more than one, run migrations as a separate step.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8000 --no-access-log"]
