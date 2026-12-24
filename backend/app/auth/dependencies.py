from datetime import datetime

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.models import UserRow
from app.auth.tokens import read_access_token
from app.config import Settings, get_settings
from app.db.session import get_session
from app.deps import get_now
from app.errors import AppError

# auto_error is off so a missing header gives the contract's 401, not FastAPI's own 403.
bearer = HTTPBearer(auto_error=False, description="Access token from login or register")


async def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    session: AsyncSession = Depends(get_session),
    settings: Settings = Depends(get_settings),
    now: datetime = Depends(get_now),
) -> UserRow:
    if credentials is None:
        raise AppError(401, "unauthenticated", "Missing or invalid access token.")
    user_id = read_access_token(credentials.credentials, now, settings)
    user = await session.get(UserRow, user_id)
    if user is None:  # a valid token for an account that no longer exists
        raise AppError(401, "unauthenticated", "Missing or invalid access token.")
    return user
