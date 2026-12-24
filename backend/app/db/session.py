"""Engine and session wiring.

Nothing here reads settings when the app is created. The engine is built on first use, so
exporting the OpenAPI file or running tests that never touch the database needs no secrets.
"""

from collections.abc import AsyncIterator

from fastapi import Depends, FastAPI, Request
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import Settings, get_settings

SessionFactory = async_sessionmaker[AsyncSession]


def get_session_factory(
    request: Request, settings: Settings = Depends(get_settings)
) -> SessionFactory:
    state = request.app.state
    factory: SessionFactory | None = getattr(state, "session_factory", None)
    if factory is None:
        engine = create_async_engine(settings.database_url, pool_pre_ping=True)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        state.session_factory = factory
        state.owned_engine = engine
    return factory


async def get_session(
    factory: SessionFactory = Depends(get_session_factory),
) -> AsyncIterator[AsyncSession]:
    """One session per request. A service commits what it wants kept. An error rolls back."""
    async with factory() as session:
        yield session


async def dispose_owned_engine(app: FastAPI) -> None:
    """Shutdown hook. Only closes an engine that `get_session_factory` created itself."""
    engine: AsyncEngine | None = getattr(app.state, "owned_engine", None)
    if engine is not None:
        await engine.dispose()
