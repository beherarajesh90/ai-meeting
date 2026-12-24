"""Shared fixtures. Database tests run against a throwaway `quorum_test` database that these
fixtures create and migrate. They never touch the `quorum` development database.

Needs the compose Postgres: `docker compose up -d` in infra/compose. Set TEST_DATABASE_URL when
your Postgres uses other credentials. The database name must end in `_test`.
"""

import asyncio
import os
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import asyncpg
import httpx2
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker
from sqlalchemy.pool import NullPool

from app.checks import to_asyncpg_dsn
from app.config import Settings, get_settings
from app.db.session import build_engine
from app.main import create_app

DEFAULT_TEST_URL = "postgresql+asyncpg://quorum:quorum@127.0.0.1:5433/quorum_test"
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


def alembic_config(url: str) -> Config:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", url)
    return config


async def _recreate_database(url: str) -> None:
    parsed = make_url(url)
    admin = parsed.set(database="postgres")
    try:
        conn = await asyncpg.connect(to_asyncpg_dsn(admin.render_as_string(hide_password=False)))
    except OSError as error:
        pytest.fail(
            f"Cannot reach PostgreSQL for the tests ({error}). "
            "Start it with: cd infra/compose && docker compose up -d postgres",
            pytrace=False,
        )
    try:
        name = parsed.database
        await conn.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{name}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
def test_db_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL", DEFAULT_TEST_URL)
    name = make_url(url).database or ""
    assert name.endswith("_test"), f"refusing to use {name!r}: test databases end in _test"
    asyncio.run(_recreate_database(url))
    command.upgrade(alembic_config(url), "head")  # sync on purpose: env.py runs its own loop
    return url


@pytest.fixture
async def engine(test_db_url: str) -> AsyncIterator[AsyncEngine]:
    # NullPool: every test has its own event loop, and a pooled connection belongs to one loop.
    engine = build_engine(test_db_url, poolclass=NullPool)
    name = make_url(test_db_url).database or ""
    assert name.endswith("_test")
    async with engine.begin() as conn:
        await conn.execute(text("TRUNCATE refresh_tokens, users CASCADE"))
    yield engine
    await engine.dispose()


class FakeClock:
    """Wall-clock stand-in for tokens and expiry."""

    def __init__(self) -> None:
        self.value = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.value

    def advance(self, **kwargs: float) -> None:
        self.value += timedelta(**kwargs)


class FakeMonotonic:
    """Stand-in for the rate limiter's clock."""

    def __init__(self) -> None:
        self.value = 1000.0

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def monotonic() -> FakeMonotonic:
    return FakeMonotonic()


@pytest.fixture
def settings(test_db_url: str) -> Settings:
    return Settings(
        _env_file=None,
        database_url=test_db_url,
        livekit_api_key="devkey",
        livekit_api_secret="devsecret-devsecret-devsecret-0000",
        jwt_secret="test-jwt-secret-0123456789abcdef-0123456789",
        internal_service_token="test-internal-token-0123456789",
        app_env="dev",
    )


@pytest.fixture
def app(
    engine: AsyncEngine, settings: Settings, clock: FakeClock, monotonic: FakeMonotonic
) -> FastAPI:
    factory = async_sessionmaker(engine, expire_on_commit=False)
    application = create_app(
        readiness_checks={}, session_factory=factory, clock=clock, monotonic=monotonic
    )
    application.dependency_overrides[get_settings] = lambda: settings
    return application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx2.AsyncClient]:
    transport = httpx2.ASGITransport(app=app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


@pytest.fixture
def offline_app() -> FastAPI:
    """An app for tests that must never reach a database: invalid input, unknown routes, errors.
    Settings are supplied here, so the test does not depend on a local .env file, and the
    database address is a closed port, so a stray query fails loudly."""
    url = "postgresql+asyncpg://nobody:nobody@127.0.0.1:1/none"
    offline = Settings(
        _env_file=None,
        database_url=url,
        livekit_api_key="devkey",
        livekit_api_secret="devsecret-devsecret-devsecret-0000",
        jwt_secret="test-jwt-secret-0123456789abcdef-0123456789",
        internal_service_token="test-internal-token-0123456789",
        app_env="dev",
    )
    factory = async_sessionmaker(build_engine(url, poolclass=NullPool), expire_on_commit=False)
    application = create_app(readiness_checks={}, session_factory=factory)
    application.dependency_overrides[get_settings] = lambda: offline
    return application
