from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import service
from app.auth.dependencies import bearer, current_user
from app.auth.models import UserRow
from app.auth.schemas import (
    AuthResponse,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RefreshResponse,
    RegisterRequest,
    User,
)
from app.config import Settings, get_settings
from app.db.session import get_session
from app.deps import client_ip, get_limiter, get_now
from app.errors import ErrorResponse
from app.ratelimit import RateLimiter

Responses = dict[int | str, dict[str, Any]]

router = APIRouter(tags=["auth"])

_unauth: Responses = {
    401: {"model": ErrorResponse, "description": "Missing, expired or invalid token"}
}
_limited: Responses = {429: {"model": ErrorResponse, "description": "rate_limited"}}


def to_user(row: UserRow) -> User:
    return User(
        id=row.id, email=row.email, display_name=row.display_name, created_at=row.created_at
    )


@router.post(
    "/auth/register",
    status_code=status.HTTP_201_CREATED,
    response_model=AuthResponse,
    responses={409: {"model": ErrorResponse, "description": "email_taken"}, **_limited},
)
async def register(
    body: RegisterRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    limiter: RateLimiter = Depends(get_limiter),
    now: datetime = Depends(get_now),
) -> AuthResponse:
    user, issued = await service.register(
        session,
        limiter,
        settings,
        now,
        client_ip(request),
        body.email,
        body.password,
        body.display_name,
    )
    return AuthResponse(user=to_user(user), tokens=issued)


@router.post(
    "/auth/login",
    response_model=AuthResponse,
    responses={
        401: {"model": ErrorResponse, "description": "invalid_credentials"},
        **_limited,
    },
)
async def login(
    body: LoginRequest,
    request: Request,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    limiter: RateLimiter = Depends(get_limiter),
    now: datetime = Depends(get_now),
) -> AuthResponse:
    user, issued = await service.login(
        session, limiter, settings, now, client_ip(request), body.email, body.password
    )
    return AuthResponse(user=to_user(user), tokens=issued)


@router.post(
    "/auth/refresh",
    response_model=RefreshResponse,
    responses={
        401: {
            "model": ErrorResponse,
            "description": "token_expired, or unauthenticated when the token is unknown or was "
            "already used. Reuse also ends the whole sign-in.",
        }
    },
)
async def refresh(
    body: RefreshRequest,
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
) -> RefreshResponse:
    return RefreshResponse(tokens=await service.refresh(session, settings, now, body.refresh_token))


@router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_unauth,
    dependencies=[Depends(bearer)],
)
async def logout(
    body: LogoutRequest,
    user: UserRow = Depends(current_user),
    session: AsyncSession = Depends(get_session),
    now: datetime = Depends(get_now),
) -> Response:
    await service.logout(session, user.id, now, body.refresh_token)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=User, responses=_unauth, dependencies=[Depends(bearer)])
async def me(user: UserRow = Depends(current_user)) -> User:
    return to_user(user)
