from collections.abc import Mapping

from fastapi import FastAPI

from app.auth.routes import router as auth_router
from app.checks import database_check, livekit_check
from app.config import get_settings
from app.errors import install_error_handlers, use_contract_errors_in_openapi
from app.health import ReadinessCheck, build_router
from app.meetings.routes import router as meetings_router

API_PREFIX = "/api/v1"


def default_checks() -> dict[str, ReadinessCheck]:
    settings = get_settings()
    return {"database": database_check(settings), "livekit": livekit_check(settings)}


def create_app(readiness_checks: Mapping[str, ReadinessCheck] | None = None) -> FastAPI:
    checks = default_checks() if readiness_checks is None else readiness_checks
    app = FastAPI(
        title="Quorum API",
        version="0.1.0",
        # Clean operation ids, because the Android client generator turns them into method names.
        generate_unique_id_function=lambda route: route.name,
    )
    install_error_handlers(app)
    app.include_router(build_router(checks))
    app.include_router(auth_router, prefix=API_PREFIX)
    app.include_router(meetings_router, prefix=API_PREFIX)
    use_contract_errors_in_openapi(app)
    return app
