from typing import Any

import pytest

from app.checks import database_check, livekit_check, livekit_http_url, to_asyncpg_dsn
from app.config import Settings

# Port 1 is never listening, so these exercise the real checks without any container.
UNREACHABLE: dict[str, Any] = {
    "database_url": "postgresql+asyncpg://u:p@127.0.0.1:1/db",
    "livekit_url_internal": "ws://127.0.0.1:1",
}


def settings() -> Settings:
    return Settings(
        _env_file=None,
        app_env="dev",
        livekit_api_key="k",
        livekit_api_secret="s",
        jwt_secret="j",
        internal_service_token="t",
        **UNREACHABLE,
    )


async def test_database_check_raises_when_the_database_is_unreachable() -> None:
    with pytest.raises(OSError):
        await database_check(settings())()


async def test_livekit_check_raises_when_the_server_is_unreachable() -> None:
    with pytest.raises(Exception):  # noqa: B017  httpx2 wraps the connection error
        await livekit_check(settings())()


def test_livekit_ws_url_becomes_http() -> None:
    assert livekit_http_url("ws://localhost:7880") == "http://localhost:7880"


def test_livekit_wss_url_becomes_https() -> None:
    assert livekit_http_url("wss://meet.example.com") == "https://meet.example.com"


def test_sqlalchemy_dsn_loses_its_driver_suffix_for_asyncpg() -> None:
    dsn = "postgresql+asyncpg://quorum:pw@db:5432/quorum"
    assert to_asyncpg_dsn(dsn) == "postgresql://quorum:pw@db:5432/quorum"


def test_plain_postgres_dsn_is_unchanged() -> None:
    assert to_asyncpg_dsn("postgresql://a:b@h/d") == "postgresql://a:b@h/d"
