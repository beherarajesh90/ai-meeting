import time
from collections.abc import AsyncIterator, Callable, Mapping
from contextlib import asynccontextmanager
from datetime import datetime

from fastapi import FastAPI

from app.auth import passwords
from app.auth.routes import router as auth_router
from app.checks import database_check, livekit_check
from app.config import get_settings
from app.db.session import SessionFactory, dispose_owned_engine
from app.errors import install_error_handlers, use_contract_errors_in_openapi
from app.health import ReadinessCheck, build_router
from app.meetings.routes import router as meetings_router
from app.observability import RequestContextMiddleware, configure_logging
from app.ratelimit import RateLimiter

API_PREFIX = "/api/v1"


def default_checks() -> dict[str, ReadinessCheck]:
    settings = get_settings()
    return {"database": database_check(settings), "livekit": livekit_check(settings)}


def create_app(
    readiness_checks: Mapping[str, ReadinessCheck] | None = None,
    *,
    session_factory: SessionFactory | None = None,
    clock: Callable[[], datetime] | None = None,
    monotonic: Callable[[], float] | None = None,
) -> FastAPI:
    """Build the app. Settings and the database engine are read on first use, never here.

    The keyword arguments exist for tests: a session factory for a test database, and clocks
    they can move.
    """
    checks = default_checks() if readiness_checks is None else readiness_checks

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await passwords.warm_up()
        yield
        await dispose_owned_engine(app)

    configure_logging()
    app = FastAPI(
        title="Quorum API",
        version="0.1.0",
        lifespan=lifespan,
        # Clean operation ids, because the Android client generator turns them into method names.
        generate_unique_id_function=lambda route: route.name,
    )
    if session_factory is not None:
        app.state.session_factory = session_factory
    if clock is not None:
        app.state.clock = clock
    app.state.limiter = RateLimiter(monotonic or time.monotonic)

    app.add_middleware(RequestContextMiddleware)
    install_error_handlers(app)
    app.include_router(build_router(checks))
    app.include_router(auth_router, prefix=API_PREFIX)
    app.include_router(meetings_router, prefix=API_PREFIX)
    use_contract_errors_in_openapi(app)
    return app
