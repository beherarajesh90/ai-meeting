"""STUB routes. They return the files in contracts/examples and do no real work yet.
The real implementation lands in milestone M1, with the same models and paths."""

from typing import Any

from fastapi import APIRouter, Depends, Response, status
from fastapi.security import HTTPBearer

from app.auth.schemas import (
    AuthResponse,
    LoginRequest,
    LogoutRequest,
    RefreshRequest,
    RefreshResponse,
    RegisterRequest,
    User,
)
from app.errors import ErrorResponse
from app.examples import load_example

bearer = HTTPBearer(auto_error=False, description="Access token from login or register")

Responses = dict[int | str, dict[str, Any]]

router = APIRouter(tags=["auth"])

_unauth: Responses = {
    401: {"model": ErrorResponse, "description": "Missing, expired or invalid token"}
}


@router.post(
    "/auth/register",
    status_code=status.HTTP_201_CREATED,
    response_model=AuthResponse,
    responses={
        409: {"model": ErrorResponse, "description": "email_taken"},
        429: {"model": ErrorResponse, "description": "rate_limited"},
    },
)
async def register(body: RegisterRequest) -> dict[str, Any]:
    return load_example("auth.register.201")


@router.post(
    "/auth/login",
    response_model=AuthResponse,
    responses={
        401: {"model": ErrorResponse, "description": "invalid_credentials"},
        429: {"model": ErrorResponse, "description": "rate_limited"},
    },
)
async def login(body: LoginRequest) -> dict[str, Any]:
    return load_example("auth.login.200")


@router.post(
    "/auth/refresh",
    response_model=RefreshResponse,
    responses={401: {"model": ErrorResponse, "description": "token_expired or unauthenticated"}},
)
async def refresh(body: RefreshRequest) -> dict[str, Any]:
    return load_example("auth.refresh.200")


@router.post(
    "/auth/logout",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=_unauth,
    dependencies=[Depends(bearer)],
)
async def logout(body: LogoutRequest) -> Response:
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=User, responses=_unauth, dependencies=[Depends(bearer)])
async def me() -> dict[str, Any]:
    return load_example("me.200")
