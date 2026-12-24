from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, Field


class MeetingStatus(StrEnum):
    created = "created"
    live = "live"
    ended = "ended"


class ArtifactStatus(StrEnum):
    none = "none"
    generating = "generating"
    ready = "ready"
    failed = "failed"


class UserSummary(BaseModel):
    id: UUID
    display_name: str


class Meeting(BaseModel):
    id: UUID
    title: str
    join_code: str
    status: MeetingStatus
    host: UserSummary
    artifact_status: ArtifactStatus
    data_deleted_at: datetime | None
    created_at: datetime
    updated_at: datetime
    started_at: datetime | None
    ended_at: datetime | None


class MeetingList(BaseModel):
    items: list[Meeting]
    next_cursor: str | None


class CreateMeetingRequest(BaseModel):
    title: str = Field(min_length=1, max_length=120)


class JoinMeetingRequest(BaseModel):
    join_code: str = Field(min_length=1, max_length=32)


class AgentNotice(BaseModel):
    meeting_agent_id: UUID
    name: str
    uses_memory: bool


class AiNotice(BaseModel):
    transcription_active: bool
    agents: list[AgentNotice]


class JoinToken(BaseModel):
    livekit_url: str
    token: str
    expires_at: datetime
    identity: str
    ai_notice: AiNotice
