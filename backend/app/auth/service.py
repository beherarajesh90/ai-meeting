"""Account rules: register, login, one-use refresh tokens, logout.

Refresh tokens rotate. Each use revokes the presented token and issues the next one in the same
family (one sign-in on one device). Presenting a token that was already used or revoked means
either a replay or a client that lost a response. Both end the whole family, and the revocation is
committed before the 401 goes out.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import passwords, tokens
from app.auth.models import RefreshTokenRow, UserRow
from app.auth.schemas import Tokens
from app.config import Settings
from app.errors import AppError
from app.ratelimit import RateLimiter, key_part, rate_limited

HOUR = 3600


def normalize_email(email: str) -> str:
    return email.strip().lower()


async def _issue_tokens(
    session: AsyncSession,
    user_id: uuid.UUID,
    family_id: uuid.UUID,
    now: datetime,
    settings: Settings,
) -> Tokens:
    # Tokens past their expiry can never be used again, so they only take up space.
    await session.execute(
        delete(RefreshTokenRow).where(
            RefreshTokenRow.user_id == user_id, RefreshTokenRow.expires_at < now
        )
    )
    access, access_expires_at = tokens.issue_access_token(user_id, now, settings)
    raw, token_hash = tokens.new_refresh_token()
    session.add(
        RefreshTokenRow(
            user_id=user_id,
            family_id=family_id,
            token_hash=token_hash,
            created_at=now,
            expires_at=now + timedelta(days=settings.refresh_token_ttl_days),
        )
    )
    return Tokens(access_token=access, refresh_token=raw, access_expires_at=access_expires_at)


async def register(
    session: AsyncSession,
    limiter: RateLimiter,
    settings: Settings,
    now: datetime,
    ip: str,
    email: str,
    password: str,
    display_name: str,
) -> tuple[UserRow, Tokens]:
    email = normalize_email(email)
    # Limits first, so a flood never reaches the expensive hash.
    for key, limit in (
        (f"register:ip:{key_part(ip)}", settings.rate_limit_register_per_ip_per_hour),
        (f"register:email:{key_part(email)}", settings.rate_limit_register_per_email_per_hour),
    ):
        wait = limiter.check_and_hit(key, limit, HOUR)
        if wait is not None:
            raise rate_limited(wait)

    user = UserRow(
        email=email,
        password_hash=await passwords.hash_password(password),
        display_name=display_name.strip(),
        created_at=now,
    )
    session.add(user)
    try:
        await (
            session.flush()
        )  # the unique constraint decides, so two racing sign-ups cannot both win
    except IntegrityError:
        await session.rollback()
        raise AppError(409, "email_taken", "An account with this email already exists.") from None
    issued = await _issue_tokens(session, user.id, uuid.uuid4(), now, settings)
    await session.commit()
    return user, issued


async def login(
    session: AsyncSession,
    limiter: RateLimiter,
    settings: Settings,
    now: datetime,
    ip: str,
    email: str,
    password: str,
) -> tuple[UserRow, Tokens]:
    email = normalize_email(email)
    ip_wait = limiter.check_and_hit(
        f"login:ip:{key_part(ip)}", settings.rate_limit_login_per_ip_per_minute, 60
    )
    if ip_wait is not None:
        raise rate_limited(ip_wait)
    failures_key = f"login:fail:{key_part(email)}"
    window = settings.rate_limit_login_failure_window_seconds
    email_wait = limiter.retry_after(
        failures_key, settings.rate_limit_login_failures_per_email, window
    )
    if email_wait is not None:
        raise rate_limited(email_wait)

    user = (
        await session.execute(select(UserRow).where(UserRow.email == email))
    ).scalar_one_or_none()
    if user is None:
        await passwords.verify_against_dummy(password)
        valid = False
    else:
        valid = await passwords.verify_password(user.password_hash, password)
    if user is None or not valid:
        limiter.hit(failures_key, window)
        raise AppError(401, "invalid_credentials", "Email or password is wrong.")

    limiter.clear(failures_key)
    if passwords.needs_rehash(user.password_hash):
        user.password_hash = await passwords.hash_password(password)
    issued = await _issue_tokens(session, user.id, uuid.uuid4(), now, settings)
    await session.commit()
    return user, issued


async def _revoke_family(session: AsyncSession, family_id: uuid.UUID, now: datetime) -> None:
    await session.execute(
        update(RefreshTokenRow)
        .where(RefreshTokenRow.family_id == family_id, RefreshTokenRow.revoked_at.is_(None))
        .values(revoked_at=now)
    )


async def refresh(
    session: AsyncSession, settings: Settings, now: datetime, raw_token: str
) -> Tokens:
    # FOR UPDATE: two requests with the same token take turns, so only one can rotate it.
    row = (
        await session.execute(
            select(RefreshTokenRow)
            .where(RefreshTokenRow.token_hash == tokens.hash_refresh_token(raw_token))
            .with_for_update()
        )
    ).scalar_one_or_none()
    if row is None:
        raise AppError(401, "unauthenticated", "Refresh token is not valid.")
    if row.revoked_at is not None:
        await _revoke_family(session, row.family_id, now)
        await session.commit()  # keep the revocation even though this request fails
        raise AppError(401, "unauthenticated", "Refresh token is not valid.")
    if row.expires_at <= now:
        raise AppError(401, "token_expired", "Refresh token has expired.")

    row.revoked_at = now
    issued = await _issue_tokens(session, row.user_id, row.family_id, now, settings)
    await session.commit()
    return issued


async def logout(session: AsyncSession, user_id: uuid.UUID, now: datetime, raw_token: str) -> None:
    """Ends the sign-in the token belongs to. A token that is unknown, or belongs to someone
    else, does nothing and gives no hint which."""
    row = (
        await session.execute(
            select(RefreshTokenRow).where(
                RefreshTokenRow.token_hash == tokens.hash_refresh_token(raw_token),
                RefreshTokenRow.user_id == user_id,
            )
        )
    ).scalar_one_or_none()
    if row is not None:
        await _revoke_family(session, row.family_id, now)
        await session.commit()
