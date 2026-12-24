"""Access tokens (signed JWTs) and refresh tokens (random strings, stored as SHA-256).

An access token proves who you are for 15 minutes and is not stored. A refresh token is one use:
see service.py for rotation.
"""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt

from app.config import Settings
from app.errors import AppError

ALGORITHM = "HS256"
ACCESS_USE = "access"
_REQUIRED = ["exp", "iat", "sub", "jti", "token_use"]


def issue_access_token(
    user_id: uuid.UUID, now: datetime, settings: Settings
) -> tuple[str, datetime]:
    expires_at = datetime.fromtimestamp(
        int((now + timedelta(seconds=settings.access_token_ttl_seconds)).timestamp()), UTC
    )
    claims = {
        "sub": str(user_id),
        "iat": int(now.timestamp()),
        "exp": int(expires_at.timestamp()),
        "jti": uuid.uuid4().hex,
        "token_use": ACCESS_USE,
    }
    return jwt.encode(claims, settings.jwt_secret, algorithm=ALGORITHM), expires_at


def read_access_token(token: str, now: datetime, settings: Settings) -> uuid.UUID:
    """Return the user id, or raise the contract's 401. Expiry is checked here against `now`
    instead of the real clock, so tests and the app agree on time."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[ALGORITHM],  # pinned: a token cannot pick its own algorithm
            options={
                "require": _REQUIRED,
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
            },
        )
        exp = claims["exp"]
        if claims["token_use"] != ACCESS_USE or not isinstance(exp, int):
            raise ValueError("wrong kind of token")
        user_id = uuid.UUID(claims["sub"])
    except (jwt.PyJWTError, ValueError, TypeError, KeyError):
        raise AppError(401, "unauthenticated", "Missing or invalid access token.") from None
    if exp <= int(now.timestamp()):
        raise AppError(401, "token_expired", "Access token has expired.")
    return user_id


def new_refresh_token() -> tuple[str, str]:
    """Return (token to hand to the client, hash to store)."""
    raw = "rt_" + secrets.token_urlsafe(32)
    return raw, hash_refresh_token(raw)


def hash_refresh_token(raw: str) -> str:
    return hashlib.sha256(raw.encode()).hexdigest()
