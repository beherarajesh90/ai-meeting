"""STUB routes. They return the files in contracts/examples and do no real work yet.
The real implementation lands in milestone M2, with the same models and paths."""

from datetime import datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.security import HTTPBearer

from app.errors import ErrorResponse
from app.examples import load_example
from app.meetings.schemas import (
    CreateMeetingRequest,
    JoinMeetingRequest,
    JoinToken,
    Meeting,
    MeetingList,
)

bearer = HTTPBearer(auto_error=False, description="Access token from login or register")

Responses = dict[int | str, dict[str, Any]]

router = APIRouter(tags=["meetings"], dependencies=[Depends(bearer)])

_common: Responses = {
    401: {"model": ErrorResponse, "description": "Missing, expired or invalid token"}
}
_not_found: Responses = {404: {"model": ErrorResponse, "description": "meeting_not_found"}}
_host_only: Responses = {403: {"model": ErrorResponse, "description": "not_meeting_host"}}


@router.post(
    "/meetings",
    status_code=status.HTTP_201_CREATED,
    response_model=Meeting,
    responses=_common,
)
async def create_meeting(body: CreateMeetingRequest) -> dict[str, Any]:
    return load_example("meetings.create.201")


@router.get("/meetings", response_model=MeetingList, responses=_common)
async def list_meetings(
    cursor: str | None = None,
    limit: int = Query(default=20, ge=1, le=100),
    updated_since: datetime | None = None,
) -> dict[str, Any]:
    return load_example("meetings.list.200")


@router.post(
    "/meetings/join",
    response_model=Meeting,
    responses={
        **_common,
        400: {"model": ErrorResponse, "description": "invalid_join_code"},
        409: {"model": ErrorResponse, "description": "meeting_ended or meeting_full"},
    },
)
async def join_meeting(body: JoinMeetingRequest) -> dict[str, Any]:
    return load_example("meetings.join.200")


@router.get(
    "/meetings/{meeting_id}",
    response_model=Meeting,
    responses={
        **_common,
        **_not_found,
        403: {"model": ErrorResponse, "description": "not_meeting_member"},
    },
)
async def get_meeting(meeting_id: UUID) -> dict[str, Any]:
    return load_example("meetings.get.200")


@router.post(
    "/meetings/{meeting_id}/join-token",
    response_model=JoinToken,
    responses={
        **_common,
        **_not_found,
        403: {"model": ErrorResponse, "description": "not_meeting_member"},
        409: {"model": ErrorResponse, "description": "meeting_ended or meeting_full"},
        503: {"model": ErrorResponse, "description": "livekit_unavailable"},
    },
)
async def join_token(meeting_id: UUID) -> dict[str, Any]:
    return load_example("meetings.join_token.200")


@router.post(
    "/meetings/{meeting_id}/end",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**_common, **_not_found, **_host_only},
)
async def end_meeting(meeting_id: UUID) -> Response:
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/meetings/{meeting_id}/data",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**_common, **_not_found, **_host_only},
)
async def delete_meeting_data(meeting_id: UUID) -> Response:
    return Response(status_code=status.HTTP_204_NO_CONTENT)
