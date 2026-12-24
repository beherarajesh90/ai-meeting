import json
import logging
from collections.abc import AsyncIterator, Iterator

import httpx2
import pytest
from fastapi import FastAPI

from app.main import create_app
from app.observability import JsonFormatter, clean_request_id

PASSWORD = "correct horse battery"


class Collect(logging.Handler):
    """Formats each record while the request is still running, as the real handler does."""

    def __init__(self) -> None:
        super().__init__()
        self.setFormatter(JsonFormatter())
        self.lines: list[dict[str, object]] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(json.loads(self.format(record)))


@pytest.fixture
def logs() -> Iterator[Collect]:
    handler = Collect()
    logger = logging.getLogger("quorum")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    yield handler
    logger.removeHandler(handler)


@pytest.fixture
def plain_app(offline_app: FastAPI) -> FastAPI:
    app = offline_app

    async def boom() -> None:
        raise RuntimeError("secret detail that must not reach the client")

    app.add_api_route("/boom", boom)
    return app


@pytest.fixture
async def plain(plain_app: FastAPI) -> AsyncIterator[httpx2.AsyncClient]:
    transport = httpx2.ASGITransport(app=plain_app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as http:
        yield http


async def test_every_response_has_a_request_id_header(plain: httpx2.AsyncClient) -> None:
    a = await plain.get("/health")
    b = await plain.get("/health")
    assert a.headers["X-Request-ID"] and a.headers["X-Request-ID"] != b.headers["X-Request-ID"]


async def test_a_sensible_incoming_id_is_kept(plain: httpx2.AsyncClient) -> None:
    response = await plain.get("/health", headers={"X-Request-ID": "trace-123.abc_DEF"})
    assert response.headers["X-Request-ID"] == "trace-123.abc_DEF"


@pytest.mark.parametrize("bad", ["has space", "x" * 65, "semi;colon", "new\tline", ""])
def test_an_odd_incoming_id_is_replaced(bad: str) -> None:
    cleaned = clean_request_id(bad)
    assert cleaned != bad and len(cleaned) == 32


async def test_error_bodies_carry_the_same_id_as_the_header(plain: httpx2.AsyncClient) -> None:
    response = await plain.get("/nope", headers={"X-Request-ID": "abc-1"})
    assert response.status_code == 404
    assert response.json() == {
        "error": {
            "code": "not_found",
            "message": "Not found.",
            "details": {},
            "request_id": "abc-1",
        }
    }


async def test_405_uses_the_contract_shape(plain: httpx2.AsyncClient) -> None:
    response = await plain.put("/health")
    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]


async def test_validation_errors_carry_the_request_id(plain: httpx2.AsyncClient) -> None:
    response = await plain.post("/api/v1/auth/login", json={"email": "x"})
    assert response.status_code == 400
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]


async def test_the_ready_503_carries_the_request_id() -> None:
    async def down() -> bool:
        return False

    app = create_app(readiness_checks={"database": down})
    async with httpx2.AsyncClient(
        transport=httpx2.ASGITransport(app=app), base_url="http://t"
    ) as c:
        response = await c.get("/ready")
    assert response.status_code == 503
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]


async def test_an_unexpected_error_is_a_500_in_the_contract_shape_with_no_details_leaked(
    plain: httpx2.AsyncClient, logs: Collect
) -> None:
    response = await plain.get("/boom")
    assert response.status_code == 500
    body = response.json()["error"]
    assert body["code"] == "internal_error"
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert "secret detail" not in response.text
    errors = [line for line in logs.lines if line["event"] == "unhandled_error"]
    assert errors and "secret detail" in str(errors[0]["exception"])  # the log has it
    assert errors[0]["request_id"] == body["request_id"]


async def test_each_request_writes_one_json_access_line(
    plain: httpx2.AsyncClient, logs: Collect
) -> None:
    await plain.get("/health", headers={"X-Request-ID": "r-1"})
    (line,) = [entry for entry in logs.lines if entry["event"] == "request"]
    assert line["request_id"] == "r-1"
    assert (line["method"], line["path"], line["status"]) == ("GET", "/health", 200)
    assert isinstance(line["duration_ms"], int | float)


async def test_logs_never_contain_credentials_emails_or_tokens(
    client: httpx2.AsyncClient, logs: Collect
) -> None:
    registered = await client.post(
        "/api/v1/auth/register",
        json={"email": "priya@example.com", "password": PASSWORD, "display_name": "Priya"},
    )
    tokens = registered.json()["tokens"]
    await client.post(
        "/api/v1/auth/login", json={"email": "priya@example.com", "password": "wrong"}
    )
    await client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    await client.get("/api/v1/me", headers={"Authorization": f"Bearer {tokens['access_token']}"})
    output = json.dumps(logs.lines)
    assert len(logs.lines) >= 4
    for secret in (
        PASSWORD,
        "priya@example.com",
        "wrong",
        tokens["refresh_token"],
        tokens["access_token"],
        "Authorization",
        "Bearer",
    ):
        assert secret not in output


async def test_a_failed_database_statement_does_not_log_its_values(
    app: FastAPI, client: httpx2.AsyncClient, logs: Collect
) -> None:
    from fastapi import Depends  # noqa: PLC0415
    from sqlalchemy import text  # noqa: PLC0415
    from sqlalchemy.ext.asyncio import AsyncSession  # noqa: PLC0415

    from app.db.session import get_session  # noqa: PLC0415

    async def broken(session: AsyncSession = Depends(get_session)) -> None:
        # A NUL byte is refused by PostgreSQL. The other value must not reach the log.
        await session.execute(
            text("SELECT :a, :b"), {"a": "a\u0000b", "b": "leaky-email@example.com"}
        )

    app.add_api_route("/db-broken", broken)
    response = await client.get("/db-broken")
    assert response.status_code == 500
    output = json.dumps(logs.lines)
    assert "unhandled_error" in output  # the failure itself is logged
    assert "leaky-email@example.com" not in output
