import asyncio
from collections.abc import Awaitable, Callable, Mapping

from fastapi import APIRouter
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from app.errors import ErrorResponse, error_response

ReadinessCheck = Callable[[], Awaitable[bool]]


class ReadyReport(BaseModel):
    status: str
    checks: dict[str, str]


async def _run(check: ReadinessCheck) -> str:
    try:
        return "ok" if await asyncio.wait_for(check(), timeout=2.0) else "down"
    except Exception:
        return "down"


def build_router(checks: Mapping[str, ReadinessCheck]) -> APIRouter:
    router = APIRouter(tags=["health"])

    @router.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    @router.get(
        "/ready",
        response_model=None,
        responses={
            200: {"model": ReadyReport},
            503: {
                "model": ErrorResponse,
                "description": "dependency_unavailable. details.checks names each dependency "
                "and whether it is ok or down.",
            },
        },
    )
    async def ready() -> Response:
        names = list(checks)
        results = await asyncio.gather(*(_run(checks[name]) for name in names))
        report = dict(zip(names, results, strict=True))
        if all(value == "ok" for value in report.values()):
            return JSONResponse({"status": "ok", "checks": report})
        return error_response(
            503, "dependency_unavailable", "A dependency is not ready.", {"checks": report}
        )

    return router
