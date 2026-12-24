"""Real responses must match the committed contracts/openapi.yaml, which Android generates from."""

import re
from typing import Any

import httpx2
import pytest
import yaml
from fastapi import FastAPI
from jsonschema import Draft202012Validator

from app.export_openapi import OPENAPI_PATH
from app.main import create_app

API = "/api/v1"
PASSWORD = "correct horse battery"
SPEC: dict[str, Any] = yaml.safe_load(OPENAPI_PATH.read_text(encoding="utf-8"))
UTC_Z = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?Z$")


def assert_matches_contract(response: httpx2.Response, method: str, template: str) -> None:
    operation = SPEC["paths"][template][method.lower()]
    declared = operation["responses"]
    assert str(response.status_code) in declared, (
        f"{method} {template} returned {response.status_code}, which openapi.yaml does not document"
    )
    content = declared[str(response.status_code)].get("content")
    if content is None:
        assert response.content == b""
        return
    schema = content["application/json"]["schema"]
    # Embed the components so "#/components/schemas/..." references resolve locally.
    root = {**schema, "components": SPEC["components"]}
    Draft202012Validator(root).validate(response.json())


def times_in(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [
            t for k, v in value.items() for t in (times_in(v) if not k.endswith("_at") else [v])
        ]
    if isinstance(value, list):
        return [t for item in value for t in times_in(item)]
    return []


async def test_every_documented_auth_response_matches_the_contract(
    client: httpx2.AsyncClient,
) -> None:
    body = {"email": "priya@example.com", "password": PASSWORD, "display_name": "Priya"}
    registered = await client.post(f"{API}/auth/register", json=body)
    assert_matches_contract(registered, "post", f"{API}/auth/register")

    duplicate = await client.post(f"{API}/auth/register", json=body)
    assert_matches_contract(duplicate, "post", f"{API}/auth/register")

    invalid = await client.post(f"{API}/auth/register", json={"email": "x"})
    assert_matches_contract(invalid, "post", f"{API}/auth/register")

    ok = await client.post(f"{API}/auth/login", json={"email": body["email"], "password": PASSWORD})
    assert_matches_contract(ok, "post", f"{API}/auth/login")
    bad = await client.post(f"{API}/auth/login", json={"email": body["email"], "password": "no"})
    assert_matches_contract(bad, "post", f"{API}/auth/login")

    tokens = ok.json()["tokens"]
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = await client.get(f"{API}/me", headers=headers)
    assert_matches_contract(me, "get", f"{API}/me")
    assert_matches_contract(await client.get(f"{API}/me"), "get", f"{API}/me")

    rotated = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert_matches_contract(rotated, "post", f"{API}/auth/refresh")
    replay = await client.post(
        f"{API}/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert_matches_contract(replay, "post", f"{API}/auth/refresh")

    fresh = (
        await client.post(f"{API}/auth/login", json={"email": body["email"], "password": PASSWORD})
    ).json()
    out = await client.post(
        f"{API}/auth/logout",
        json={"refresh_token": fresh["tokens"]["refresh_token"]},
        headers={"Authorization": f"Bearer {fresh['tokens']['access_token']}"},
    )
    assert_matches_contract(out, "post", f"{API}/auth/logout")
    assert_matches_contract(
        await client.post(f"{API}/auth/logout", json={"refresh_token": "x"}),
        "post",
        f"{API}/auth/logout",
    )


async def test_rate_limit_responses_match_the_contract(
    client: httpx2.AsyncClient, settings: Any
) -> None:
    settings.rate_limit_login_per_ip_per_minute = 1
    creds = {"email": "a@example.com", "password": "whatever-it-is"}
    await client.post(f"{API}/auth/login", json=creds)
    limited = await client.post(f"{API}/auth/login", json=creds)
    assert limited.status_code == 429
    assert_matches_contract(limited, "post", f"{API}/auth/login")


async def test_times_are_utc_with_a_z_suffix(client: httpx2.AsyncClient) -> None:
    response = await client.post(
        f"{API}/auth/register",
        json={"email": "t@example.com", "password": PASSWORD, "display_name": "T"},
    )
    stamps = times_in(response.json())
    assert len(stamps) == 2  # user.created_at and tokens.access_expires_at
    assert all(UTC_Z.match(stamp) for stamp in stamps), stamps


MID = "b7e2f9a1-1111-4222-8333-444455556666"
MEETING = f"{API}/meetings/{{meeting_id}}"

# (method, real path, spec template, body, expected status)
STUB_CASES: list[tuple[str, str, str, dict[str, Any] | None, int]] = [
    ("POST", f"{API}/meetings", f"{API}/meetings", {"title": "Sprint planning"}, 201),
    ("GET", f"{API}/meetings", f"{API}/meetings", None, 200),
    ("POST", f"{API}/meetings/join", f"{API}/meetings/join", {"join_code": "KQR-482"}, 200),
    ("GET", f"{API}/meetings/{MID}", MEETING, None, 200),
    ("POST", f"{API}/meetings/{MID}/join-token", f"{MEETING}/join-token", None, 200),
    ("POST", f"{API}/meetings/{MID}/end", f"{MEETING}/end", None, 204),
    ("DELETE", f"{API}/meetings/{MID}/data", f"{MEETING}/data", None, 204),
    ("POST", f"{API}/meetings", f"{API}/meetings", {}, 400),
]


@pytest.mark.parametrize(("method", "path", "template", "body", "status"), STUB_CASES)
async def test_meetings_stub_responses_match_the_contract(
    offline_app: FastAPI,
    method: str,
    path: str,
    template: str,
    body: dict[str, Any] | None,
    status: int,
) -> None:
    transport = httpx2.ASGITransport(app=offline_app)
    async with httpx2.AsyncClient(transport=transport, base_url="http://test") as http:
        response = await http.request(method, path, json=body)
    assert response.status_code == status
    assert_matches_contract(response, method, template)


async def test_health_and_both_ready_outcomes_match_the_contract() -> None:
    async def up() -> bool:
        return True

    async def down() -> bool:
        return False

    for checks, status in (({"database": up}, 200), ({"database": down}, 503)):
        app = create_app(readiness_checks=checks)
        async with httpx2.AsyncClient(
            transport=httpx2.ASGITransport(app=app), base_url="http://test"
        ) as http:
            health = await http.get("/health")
            ready = await http.get("/ready")
        assert_matches_contract(health, "get", "/health")
        assert ready.status_code == status
        assert_matches_contract(ready, "get", "/ready")
