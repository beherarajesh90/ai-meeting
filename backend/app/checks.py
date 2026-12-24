"""Real readiness checks used by the running app. Tests pass fakes instead."""

import asyncpg
import httpx2

from app.config import Settings
from app.health import ReadinessCheck


def livekit_http_url(ws_url: str) -> str:
    return ws_url.replace("wss://", "https://", 1).replace("ws://", "http://", 1)


def to_asyncpg_dsn(sqlalchemy_dsn: str) -> str:
    return sqlalchemy_dsn.replace("postgresql+asyncpg://", "postgresql://", 1)


def database_check(settings: Settings) -> ReadinessCheck:
    async def check() -> bool:
        conn = await asyncpg.connect(to_asyncpg_dsn(settings.database_url), timeout=2)
        try:
            value = await conn.fetchval("SELECT 1")
            return bool(value == 1)
        finally:
            await conn.close()

    return check


def livekit_check(settings: Settings) -> ReadinessCheck:
    async def check() -> bool:
        async with httpx2.AsyncClient(timeout=2) as client:
            response = await client.get(livekit_http_url(settings.livekit_url_internal))
        return response.status_code == 200

    return check
