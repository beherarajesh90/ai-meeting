import re
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.auth.schemas import AuthResponse, RefreshResponse, User
from app.examples import EXAMPLES_DIR, load_example
from app.export_openapi import OPENAPI_PATH, render
from app.main import create_app

MID = "b7e2f9a1-1111-4222-8333-444455556666"

# (method, path, request body or None, expected status, example name or None for no body)
CASES: list[tuple[str, str, dict[str, Any] | None, int, str | None]] = [
    ("POST", "/api/v1/meetings", {"title": "Sprint planning"}, 201, "meetings.create.201"),
    ("GET", "/api/v1/meetings", None, 200, "meetings.list.200"),
    ("POST", "/api/v1/meetings/join", {"join_code": "KQR-482"}, 200, "meetings.join.200"),
    ("GET", f"/api/v1/meetings/{MID}", None, 200, "meetings.get.200"),
    ("POST", f"/api/v1/meetings/{MID}/join-token", None, 200, "meetings.join_token.200"),
    ("POST", f"/api/v1/meetings/{MID}/end", None, 204, None),
    ("DELETE", f"/api/v1/meetings/{MID}/data", None, 204, None),
]


@pytest.fixture
def client(offline_app: FastAPI) -> TestClient:
    return TestClient(offline_app)


@pytest.mark.parametrize(("method", "path", "body", "status", "example"), CASES)
def test_stub_returns_its_example_file(
    client: TestClient,
    method: str,
    path: str,
    body: dict[str, Any] | None,
    status: int,
    example: str | None,
) -> None:
    response = client.request(method, path, json=body)
    assert response.status_code == status
    if example is None:
        assert response.content == b""
    else:
        assert response.json() == load_example(example)


# Auth is real since M1, so its example files document the responses instead of feeding a stub.
# Each one must still decode with the same model the route returns.
AUTH_EXAMPLES: dict[str, type[BaseModel]] = {
    "auth.register.201": AuthResponse,
    "auth.login.200": AuthResponse,
    "auth.refresh.200": RefreshResponse,
    "me.200": User,
}


@pytest.mark.parametrize(("name", "model"), AUTH_EXAMPLES.items())
def test_auth_example_files_decode_with_the_route_models(name: str, model: type[BaseModel]) -> None:
    model.model_validate(load_example(name))


def test_every_example_file_is_used_by_a_stub_or_a_model_check() -> None:
    used = {case[4] for case in CASES if case[4]} | set(AUTH_EXAMPLES) | {"error.example"}
    on_disk = {p.stem for p in EXAMPLES_DIR.glob("*.json")}
    assert on_disk == used


def test_invalid_body_returns_400_with_the_contract_error_shape(client: TestClient) -> None:
    response = client.post("/api/v1/auth/register", json={"email": "not-an-email"})
    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert {"message", "details", "request_id"} <= error.keys()


def test_short_password_is_rejected(client: TestClient) -> None:
    body = {"email": "a@b.co", "password": "short", "display_name": "A"}
    assert client.post("/api/v1/auth/register", json=body).status_code == 400


def test_error_example_matches_the_error_model() -> None:
    from app.errors import ErrorResponse

    ErrorResponse.model_validate(load_example("error.example"))


def test_openapi_documents_400_not_422() -> None:
    text = render()
    assert not re.search(r"^\s+'?422'?:", text, re.MULTILINE)
    assert "HTTPValidationError" not in text


def test_committed_openapi_matches_the_code() -> None:
    assert OPENAPI_PATH.exists(), "run: uv run python -m app.export_openapi"
    assert OPENAPI_PATH.read_text(encoding="utf-8") == render()


PUBLIC = {
    ("post", "/api/v1/auth/register"),
    ("post", "/api/v1/auth/login"),
    ("post", "/api/v1/auth/refresh"),
    ("get", "/health"),
    ("get", "/ready"),
}


def test_every_route_except_the_public_ones_declares_bearer_security() -> None:
    schema = create_app(readiness_checks={}).openapi()
    for path, item in schema["paths"].items():
        for method, operation in item.items():
            secured = bool(operation.get("security"))
            assert secured != ((method, path) in PUBLIC), f"{method} {path}"


def test_validation_400_keeps_the_route_specific_description() -> None:
    schema = create_app(readiness_checks={}).openapi()
    description = schema["paths"]["/api/v1/meetings/join"]["post"]["responses"]["400"][
        "description"
    ]
    assert "invalid_join_code" in description


def test_list_example_has_distinct_ids_and_codes() -> None:
    items = load_example("meetings.list.200")["items"]
    assert len({m["id"] for m in items}) == len(items)
    assert len({m["join_code"] for m in items}) == len(items)
    assert all(m["created_at"] <= (m["ended_at"] or m["created_at"]) for m in items)


def test_ready_documents_both_outcomes_with_the_contract_error_shape() -> None:
    responses = create_app(readiness_checks={}).openapi()["paths"]["/ready"]["get"]["responses"]
    assert set(responses) == {"200", "503"}
    assert responses["503"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/ErrorResponse"
    }


def test_error_body_always_carries_details_and_request_id() -> None:
    schema = create_app(readiness_checks={}).openapi()["components"]["schemas"]["ErrorBody"]
    assert set(schema["required"]) == {"code", "message", "details", "request_id"}
