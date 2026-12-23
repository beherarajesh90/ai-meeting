import asyncio
from collections.abc import Awaitable, Callable, Mapping

from fastapi import APIRouter, Response

ReadinessCheck = Callable[[], Awaitable[bool]]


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

    @router.get("/ready")
    async def ready(response: Response) -> dict[str, object]:
        names = list(checks)
        results = await asyncio.gather(*(_run(checks[name]) for name in names))
        report = dict(zip(names, results, strict=True))
        healthy = all(value == "ok" for value in report.values())
        if not healthy:
            response.status_code = 503
        return {"status": "ok" if healthy else "unavailable", "checks": report}

    return router
