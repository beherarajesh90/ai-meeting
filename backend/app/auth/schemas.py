import unicodedata
from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


class User(BaseModel):
    id: UUID
    email: str
    display_name: str
    created_at: datetime


class Tokens(BaseModel):
    access_token: str
    refresh_token: str
    access_expires_at: datetime


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)

    @field_validator("display_name")
    @classmethod
    def printable_and_not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("display_name must not be blank")
        # NUL and other control characters: PostgreSQL rejects NUL, and the rest only cause trouble.
        if any(unicodedata.category(char) == "Cc" for char in value):
            raise ValueError("display_name must not contain control characters")
        return value


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


# What new_refresh_token() produces. Constraining it bounds the input and rejects odd text,
# for example a lone surrogate that cannot be encoded.
RefreshTokenField = Annotated[str, Field(min_length=1, max_length=200, pattern=r"^[A-Za-z0-9_-]+$")]


class RefreshRequest(BaseModel):
    refresh_token: RefreshTokenField


class LogoutRequest(BaseModel):
    refresh_token: RefreshTokenField


class AuthResponse(BaseModel):
    user: User
    tokens: Tokens


class RefreshResponse(BaseModel):
    tokens: Tokens
