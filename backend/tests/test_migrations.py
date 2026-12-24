import asyncio
from collections.abc import AsyncIterator
from pathlib import Path

import asyncpg
import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy import inspect
from sqlalchemy.engine import Connection, make_url
from sqlalchemy.ext.asyncio import create_async_engine
from sqlalchemy.pool import NullPool

import app.auth.models  # noqa: F401
from app.checks import to_asyncpg_dsn
from app.db.base import Base

SCRATCH = "quorum_migration_test"
ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


@pytest.fixture
async def scratch_url(test_db_url: str) -> AsyncIterator[str]:
    """A separate database, so downgrading here cannot disturb the one other tests share."""
    parsed = make_url(test_db_url)
    admin = parsed.set(database="postgres").render_as_string(hide_password=False)
    conn = await asyncpg.connect(to_asyncpg_dsn(admin))
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{SCRATCH}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{SCRATCH}"')
    finally:
        await conn.close()
    yield parsed.set(database=SCRATCH).render_as_string(hide_password=False)
    conn = await asyncpg.connect(to_asyncpg_dsn(admin))
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{SCRATCH}" WITH (FORCE)')
    finally:
        await conn.close()


def config_for(url: str) -> Config:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("sqlalchemy.url", url)
    return config


async def table_names(url: str) -> set[str]:
    engine = create_async_engine(url, poolclass=NullPool)
    try:
        async with engine.connect() as conn:
            return set(await conn.run_sync(lambda c: inspect(c).get_table_names()))
    finally:
        await engine.dispose()


async def test_upgrade_creates_the_tables_and_downgrade_removes_them(scratch_url: str) -> None:
    config = config_for(scratch_url)
    await asyncio.to_thread(command.upgrade, config, "head")
    assert {"users", "refresh_tokens"} <= await table_names(scratch_url)
    await asyncio.to_thread(command.downgrade, config, "base")
    assert not {"users", "refresh_tokens"} & await table_names(scratch_url)
    await asyncio.to_thread(command.upgrade, config, "head")
    assert {"users", "refresh_tokens"} <= await table_names(scratch_url)


async def test_models_and_migrations_describe_the_same_schema(scratch_url: str) -> None:
    await asyncio.to_thread(command.upgrade, config_for(scratch_url), "head")
    engine = create_async_engine(scratch_url, poolclass=NullPool)

    def differences(conn: Connection) -> list[object]:
        found: list[object] = compare_metadata(MigrationContext.configure(conn), Base.metadata)
        return found

    try:
        async with engine.connect() as conn:
            assert await conn.run_sync(differences) == []
    finally:
        await engine.dispose()
