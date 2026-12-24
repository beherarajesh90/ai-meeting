import uuid
from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.auth import passwords, tokens
from app.config import Settings
from app.errors import AppError

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


def make_settings(**changes: object) -> Settings:
    base: dict[str, object] = {
        "livekit_api_key": "devkey",
        "livekit_api_secret": "devsecret-devsecret-devsecret-0000",
        "jwt_secret": "test-jwt-secret-0123456789abcdef-0123456789",
        "internal_service_token": "test-internal-token-0123456789",
        "app_env": "dev",
    }
    return Settings(_env_file=None, **{**base, **changes})  # type: ignore[arg-type]


def test_access_token_round_trips_and_expires_after_the_configured_time() -> None:
    settings = make_settings()
    user_id = uuid.uuid4()
    token, expires_at = tokens.issue_access_token(user_id, NOW, settings)
    assert expires_at == NOW + timedelta(seconds=900)
    assert tokens.read_access_token(token, NOW, settings) == user_id
    assert tokens.read_access_token(token, expires_at - timedelta(seconds=1), settings) == user_id
    with pytest.raises(AppError) as error:
        tokens.read_access_token(token, expires_at, settings)
    assert error.value.code == "token_expired"


def encode(claims: dict[str, object], secret: str, algorithm: str = "HS256") -> str:
    return jwt.encode(claims, secret, algorithm=algorithm)


def valid_claims() -> dict[str, object]:
    return {
        "sub": str(uuid.uuid4()),
        "iat": int(NOW.timestamp()),
        "exp": int((NOW + timedelta(minutes=5)).timestamp()),
        "jti": "x",
        "token_use": "access",
    }


@pytest.mark.parametrize(
    "make_token",
    [
        pytest.param(lambda s: "not-a-jwt", id="garbage"),
        pytest.param(
            lambda s: encode(valid_claims(), "some-other-secret-0123456789abcdef"), id="wrong key"
        ),
        pytest.param(lambda s: jwt.encode(valid_claims(), None, algorithm="none"), id="alg none"),
        pytest.param(
            lambda s: encode({**valid_claims(), "token_use": "refresh"}, s.jwt_secret),
            id="wrong use",
        ),
        pytest.param(
            lambda s: encode({**valid_claims(), "sub": "not-a-uuid"}, s.jwt_secret), id="bad sub"
        ),
        pytest.param(
            lambda s: encode({k: v for k, v in valid_claims().items() if k != "exp"}, s.jwt_secret),
            id="no exp",
        ),
        pytest.param(
            lambda s: encode(valid_claims(), s.jwt_secret * 2, algorithm="HS512"),
            id="other algorithm",
        ),
    ],
)
def test_bad_access_tokens_are_unauthenticated(make_token) -> None:  # type: ignore[no-untyped-def]
    settings = make_settings()
    with pytest.raises(AppError) as error:
        tokens.read_access_token(make_token(settings), NOW, settings)
    assert error.value.status_code == 401
    assert error.value.code == "unauthenticated"


def test_refresh_tokens_are_random_and_only_their_hash_is_kept() -> None:
    raw1, hash1 = tokens.new_refresh_token()
    raw2, _ = tokens.new_refresh_token()
    assert raw1 != raw2
    assert hash1 == tokens.hash_refresh_token(raw1)
    assert len(hash1) == 64
    assert raw1 not in hash1


async def test_password_hash_verifies_and_is_argon2id() -> None:
    hashed = await passwords.hash_password("correct horse battery")
    assert hashed.startswith("$argon2id$")
    assert await passwords.verify_password(hashed, "correct horse battery")
    assert not await passwords.verify_password(hashed, "wrong")


async def test_a_malformed_stored_hash_is_a_failed_check_not_a_crash() -> None:
    assert not await passwords.verify_password("not-a-hash", "whatever")


async def test_two_hashes_of_one_password_differ() -> None:
    assert await passwords.hash_password("same-password") != await passwords.hash_password(
        "same-password"
    )
