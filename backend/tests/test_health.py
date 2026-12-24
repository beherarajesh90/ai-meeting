from collections.abc import Awaitable, Callable

import pytest
from fastapi.testclient import TestClient

from app.main import create_app

Check = Callable[[], Awaitable[bool]]


async def ok() -> bool:
    return True


async def down() -> bool:
    return False


async def boom() -> bool:
    raise ConnectionError("unreachable")


def client_with(**checks: Check) -> TestClient:
    return TestClient(create_app(readiness_checks=checks))


def test_health_returns_ok_without_touching_dependencies() -> None:
    client = client_with(database=boom, livekit=boom)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_is_200_when_every_check_passes() -> None:
    client = client_with(database=ok, livekit=ok)
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {
        "status": "ok",
        "checks": {"database": "ok", "livekit": "ok"},
    }


@pytest.mark.parametrize("failing", ["database", "livekit"])
def test_ready_is_503_and_names_the_failing_dependency(failing: str) -> None:
    checks: dict[str, Check] = {"database": ok, "livekit": ok}
    checks[failing] = down
    response = client_with(**checks).get("/ready")
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "dependency_unavailable"
    assert error["request_id"]  # the middleware always assigns one
    assert error["details"]["checks"][failing] == "down"


def test_ready_treats_a_check_that_raises_as_down() -> None:
    response = client_with(database=boom, livekit=ok).get("/ready")
    assert response.status_code == 503
    assert response.json()["error"]["details"]["checks"]["database"] == "down"
