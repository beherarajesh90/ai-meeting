"""Auth against a real PostgreSQL, through the real app. One test per rule in docs/contracts.md
and the M1 roadmap."""

import asyncio
import re
from typing import Any

import httpx2
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from app.auth import passwords
from app.config import Settings

API = "/api/v1"
PASSWORD = "correct horse battery"
EMAIL = "priya@example.com"


async def register(
    client: httpx2.AsyncClient, email: str = EMAIL, password: str = PASSWORD, name: str = "Priya"
) -> httpx2.Response:
    return await client.post(
        f"{API}/auth/register", json={"email": email, "password": password, "display_name": name}
    )


async def login(
    client: httpx2.AsyncClient, email: str = EMAIL, password: str = PASSWORD
) -> httpx2.Response:
    return await client.post(f"{API}/auth/login", json={"email": email, "password": password})


async def refresh(client: httpx2.AsyncClient, token: str) -> httpx2.Response:
    return await client.post(f"{API}/auth/refresh", json={"refresh_token": token})


def bearer(access_token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {access_token}"}


async def signed_up(client: httpx2.AsyncClient, email: str = EMAIL) -> dict[str, Any]:
    response = await register(client, email=email)
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


async def query(engine: AsyncEngine, sql: str, **params: Any) -> list[Any]:
    async with engine.begin() as conn:
        result = await conn.execute(text(sql), params)
        return list(result.all()) if result.returns_rows else []


# ---- register ---------------------------------------------------------------------------


async def test_register_returns_the_user_and_tokens(client: httpx2.AsyncClient) -> None:
    response = await register(client, email="Priya@Example.COM")
    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "priya@example.com"
    assert body["user"]["display_name"] == "Priya"
    assert set(body["tokens"]) == {"access_token", "refresh_token", "access_expires_at"}
    assert "password" not in response.text
    assert body["tokens"]["access_expires_at"] == "2026-01-01T12:15:00Z"


async def test_the_password_is_stored_as_an_argon2_hash(
    client: httpx2.AsyncClient, engine: AsyncEngine
) -> None:
    await signed_up(client)
    (row,) = await query(engine, "SELECT password_hash FROM users")
    assert row[0].startswith("$argon2id$")
    assert PASSWORD not in row[0]


async def test_a_second_account_with_the_same_email_is_refused_in_any_case(
    client: httpx2.AsyncClient,
) -> None:
    await signed_up(client)
    response = await register(client, email="PRIYA@example.com")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "email_taken"


async def test_two_sign_ups_racing_for_one_email_produce_one_account(
    client: httpx2.AsyncClient, engine: AsyncEngine
) -> None:
    responses = await asyncio.gather(register(client), register(client))
    assert sorted(r.status_code for r in responses) == [201, 409]
    assert (await query(engine, "SELECT count(*) FROM users"))[0][0] == 1


@pytest.mark.parametrize(
    "body",
    [
        {"email": "not-an-email", "password": PASSWORD, "display_name": "P"},
        {"email": EMAIL, "password": "short", "display_name": "P"},
        {"email": EMAIL, "password": PASSWORD, "display_name": "   "},
        {"email": EMAIL, "password": PASSWORD},
    ],
)
async def test_invalid_sign_ups_are_400_and_never_echo_the_password(
    client: httpx2.AsyncClient, body: dict[str, str]
) -> None:
    response = await client.post(f"{API}/auth/register", json=body)
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"
    assert PASSWORD not in response.text and "short" not in response.text


# ---- login ------------------------------------------------------------------------------


async def test_login_with_the_right_password_returns_the_user_and_tokens(
    client: httpx2.AsyncClient,
) -> None:
    registered = await signed_up(client)
    response = await login(client, email="PRIYA@example.com")
    assert response.status_code == 200
    assert response.json()["user"]["id"] == registered["user"]["id"]
    assert response.json()["tokens"]["refresh_token"] != registered["tokens"]["refresh_token"]


async def test_a_wrong_password_and_an_unknown_email_look_the_same(
    client: httpx2.AsyncClient,
) -> None:
    await signed_up(client)
    wrong = await login(client, password="not the password")
    unknown = await login(client, email="nobody@example.com")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["error"]["code"] == unknown.json()["error"]["code"] == "invalid_credentials"
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


async def test_an_unknown_email_still_pays_for_a_password_check(
    client: httpx2.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    original = passwords.verify_against_dummy

    async def spy(password: str) -> None:
        calls.append(password)
        await original(password)

    monkeypatch.setattr(passwords, "verify_against_dummy", spy)
    await login(client, email="nobody@example.com")
    assert calls == [PASSWORD]


# ---- access tokens and GET /me ----------------------------------------------------------


async def test_me_returns_the_signed_in_user(client: httpx2.AsyncClient) -> None:
    registered = await signed_up(client)
    response = await client.get(f"{API}/me", headers=bearer(registered["tokens"]["access_token"]))
    assert response.status_code == 200
    assert response.json() == registered["user"]


@pytest.mark.parametrize(
    "headers",
    [{}, {"Authorization": "Bearer nonsense"}, {"Authorization": "Basic abc"}],
    ids=["no header", "garbage token", "wrong scheme"],
)
async def test_me_without_a_valid_token_is_401_unauthenticated(
    client: httpx2.AsyncClient, headers: dict[str, str]
) -> None:
    response = await client.get(f"{API}/me", headers=headers)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


async def test_an_expired_access_token_says_token_expired(
    client: httpx2.AsyncClient, clock: Any
) -> None:
    registered = await signed_up(client)
    clock.advance(minutes=15)
    response = await client.get(f"{API}/me", headers=bearer(registered["tokens"]["access_token"]))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "token_expired"


async def test_a_refresh_token_is_not_accepted_as_an_access_token(
    client: httpx2.AsyncClient,
) -> None:
    registered = await signed_up(client)
    response = await client.get(f"{API}/me", headers=bearer(registered["tokens"]["refresh_token"]))
    assert response.status_code == 401


async def test_a_valid_token_for_a_deleted_account_is_401(
    client: httpx2.AsyncClient, engine: AsyncEngine
) -> None:
    registered = await signed_up(client)
    await query(engine, "DELETE FROM users")
    response = await client.get(f"{API}/me", headers=bearer(registered["tokens"]["access_token"]))
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


# ---- refresh: one use, rotating ---------------------------------------------------------


async def test_refresh_returns_new_tokens_wrapped_in_tokens(client: httpx2.AsyncClient) -> None:
    registered = await signed_up(client)
    old = registered["tokens"]
    response = await refresh(client, old["refresh_token"])
    assert response.status_code == 200
    assert set(response.json()) == {"tokens"}
    new = response.json()["tokens"]
    assert new["refresh_token"] != old["refresh_token"]
    me = await client.get(f"{API}/me", headers=bearer(new["access_token"]))
    assert me.status_code == 200


async def test_refresh_tokens_are_stored_only_as_hashes(
    client: httpx2.AsyncClient, engine: AsyncEngine
) -> None:
    registered = await signed_up(client)
    raw = registered["tokens"]["refresh_token"]
    hashes = [row[0] for row in await query(engine, "SELECT token_hash FROM refresh_tokens")]
    assert raw not in hashes
    assert all(re.fullmatch(r"[0-9a-f]{64}", h) for h in hashes)


async def test_a_used_refresh_token_cannot_be_used_again(client: httpx2.AsyncClient) -> None:
    registered = await signed_up(client)
    old = registered["tokens"]["refresh_token"]
    assert (await refresh(client, old)).status_code == 200
    again = await refresh(client, old)
    assert again.status_code == 401
    assert again.json()["error"]["code"] == "unauthenticated"


async def test_reusing_a_spent_token_also_ends_the_newer_one(client: httpx2.AsyncClient) -> None:
    registered = await signed_up(client)
    spent = registered["tokens"]["refresh_token"]
    newer = (await refresh(client, spent)).json()["tokens"]["refresh_token"]
    assert (await refresh(client, spent)).status_code == 401  # the replay
    # The revocation was committed even though that request failed, so the newer token is dead.
    assert (await refresh(client, newer)).status_code == 401


async def test_reuse_ends_only_that_sign_in_not_the_users_other_devices(
    client: httpx2.AsyncClient,
) -> None:
    phone = await signed_up(client)
    tablet = (await login(client)).json()
    spent = phone["tokens"]["refresh_token"]
    await refresh(client, spent)
    await refresh(client, spent)
    assert (await refresh(client, tablet["tokens"]["refresh_token"])).status_code == 200


async def test_two_refreshes_with_the_same_token_cannot_both_succeed(
    client: httpx2.AsyncClient,
) -> None:
    registered = await signed_up(client)
    token = registered["tokens"]["refresh_token"]
    responses = await asyncio.gather(*(refresh(client, token) for _ in range(4)))
    assert sorted(r.status_code for r in responses).count(200) == 1


async def test_an_unknown_refresh_token_is_unauthenticated(client: httpx2.AsyncClient) -> None:
    response = await refresh(client, "rt_does-not-exist")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


async def test_an_expired_refresh_token_says_token_expired(
    client: httpx2.AsyncClient, clock: Any
) -> None:
    registered = await signed_up(client)
    clock.advance(days=30, seconds=1)
    response = await refresh(client, registered["tokens"]["refresh_token"])
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "token_expired"


async def test_expired_refresh_rows_are_removed_when_new_tokens_are_issued(
    client: httpx2.AsyncClient, engine: AsyncEngine, clock: Any
) -> None:
    await signed_up(client)
    clock.advance(days=31)
    await login(client)
    assert (await query(engine, "SELECT count(*) FROM refresh_tokens"))[0][0] == 1


# ---- logout -----------------------------------------------------------------------------


async def test_logout_kills_that_refresh_token_and_says_204(client: httpx2.AsyncClient) -> None:
    registered = await signed_up(client)
    tokens = registered["tokens"]
    response = await client.post(
        f"{API}/auth/logout",
        json={"refresh_token": tokens["refresh_token"]},
        headers=bearer(tokens["access_token"]),
    )
    assert response.status_code == 204
    assert response.content == b""
    assert (await refresh(client, tokens["refresh_token"])).status_code == 401


async def test_logout_ends_only_its_own_sign_in(client: httpx2.AsyncClient) -> None:
    phone = (await signed_up(client))["tokens"]
    tablet = (await login(client)).json()["tokens"]
    await client.post(
        f"{API}/auth/logout",
        json={"refresh_token": phone["refresh_token"]},
        headers=bearer(phone["access_token"]),
    )
    assert (await refresh(client, tablet["refresh_token"])).status_code == 200


async def test_logout_with_an_unknown_token_is_still_204(client: httpx2.AsyncClient) -> None:
    tokens = (await signed_up(client))["tokens"]
    response = await client.post(
        f"{API}/auth/logout",
        json={"refresh_token": "rt_unknown"},
        headers=bearer(tokens["access_token"]),
    )
    assert response.status_code == 204


async def test_logout_cannot_revoke_someone_elses_token(client: httpx2.AsyncClient) -> None:
    mine = (await signed_up(client))["tokens"]
    theirs = (await signed_up(client, email="sam@example.com"))["tokens"]
    response = await client.post(
        f"{API}/auth/logout",
        json={"refresh_token": theirs["refresh_token"]},
        headers=bearer(mine["access_token"]),
    )
    assert response.status_code == 204  # no hint either way
    assert (await refresh(client, theirs["refresh_token"])).status_code == 200


async def test_logout_needs_a_signed_in_caller(client: httpx2.AsyncClient) -> None:
    response = await client.post(f"{API}/auth/logout", json={"refresh_token": "rt_x"})
    assert response.status_code == 401


# ---- rate limits ------------------------------------------------------------------------


def assert_rate_limited(response: httpx2.Response) -> None:
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "rate_limited"
    wait = int(response.headers["Retry-After"])
    assert wait >= 1
    assert response.json()["error"]["details"]["retry_after_seconds"] == wait


async def test_login_is_limited_per_address(
    client: httpx2.AsyncClient, settings: Settings, monotonic: Any
) -> None:
    settings.rate_limit_login_per_ip_per_minute = 3
    await signed_up(client)
    for _ in range(3):
        assert (await login(client)).status_code == 200
    assert_rate_limited(await login(client))
    monotonic.advance(61)
    assert (await login(client)).status_code == 200


async def test_repeated_wrong_passwords_lock_one_email_for_a_while(
    client: httpx2.AsyncClient, settings: Settings, monotonic: Any
) -> None:
    await signed_up(client)
    for _ in range(settings.rate_limit_login_failures_per_email):
        assert (await login(client, password="nope nope nope")).status_code == 401
    assert_rate_limited(await login(client))  # even the right password waits
    assert (await login(client, email="other@example.com")).status_code == 401  # others are fine
    monotonic.advance(settings.rate_limit_login_failure_window_seconds + 1)
    assert (await login(client)).status_code == 200


async def test_a_good_login_resets_the_failure_count(
    client: httpx2.AsyncClient, settings: Settings
) -> None:
    await signed_up(client)
    allowed = settings.rate_limit_login_failures_per_email - 1
    for _ in range(2):
        for _ in range(allowed):
            assert (await login(client, password="nope nope nope")).status_code == 401
        assert (await login(client)).status_code == 200


async def test_sign_ups_are_limited_per_address(
    client: httpx2.AsyncClient, settings: Settings, monotonic: Any
) -> None:
    settings.rate_limit_register_per_ip_per_hour = 2
    assert (await register(client, email="a@example.com")).status_code == 201
    assert (await register(client, email="b@example.com")).status_code == 201
    assert_rate_limited(await register(client, email="c@example.com"))
    monotonic.advance(3601)
    assert (await register(client, email="c@example.com")).status_code == 201


async def test_sign_ups_are_limited_per_email(
    client: httpx2.AsyncClient, settings: Settings
) -> None:
    for _ in range(settings.rate_limit_register_per_email_per_hour):
        await register(client)  # the first succeeds, the rest are 409, and every one counts
    assert_rate_limited(await register(client))


async def test_limits_are_checked_before_any_password_hashing(
    client: httpx2.AsyncClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings.rate_limit_register_per_ip_per_hour = 1
    await register(client, email="a@example.com")
    hashed: list[str] = []
    original = passwords.hash_password

    async def spy(password: str) -> str:
        hashed.append(password)
        return await original(password)

    monkeypatch.setattr(passwords, "hash_password", spy)
    assert_rate_limited(await register(client, email="b@example.com"))
    assert hashed == []
