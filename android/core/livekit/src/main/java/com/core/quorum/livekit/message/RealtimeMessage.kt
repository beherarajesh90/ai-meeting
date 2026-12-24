package com.core.quorum.livekit.message

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

@Serializable
data class RealtimeEnvelope(
    val v: Int,
    val type: String,
    val id: String,
    val ts: String,
    @SerialName("meeting_id") val meetingId: String,
    val payload: JsonObject,
)

@Serializable
data class TranscriptLink(
    val title: String,
    val url: String,
)

sealed interface RealtimeMessage {
    val id: String
    val ts: String
    val meetingId: String

    @Serializable
    data class TranscriptPartialPayload(
        @SerialName("segment_key") val segmentKey: String,
        @SerialName("speaker_kind") val speakerKind: String,
        @SerialName("speaker_id") val speakerId: String,
        @SerialName("speaker_name") val speakerName: String,
        val text: String,
    )

    @Serializable
    data class TranscriptPartial(
        override val id: String,
        override val ts: String,
        override val meetingId: String,
        val payload: TranscriptPartialPayload,
    ) : RealtimeMessage

    @Serializable
    data class TranscriptFinalPayload(
        @SerialName("segment_key") val segmentKey: String,
        val seq: Long,
        @SerialName("speaker_kind") val speakerKind: String,
        @SerialName("speaker_id") val speakerId: String,
        @SerialName("speaker_name") val speakerName: String,
        val text: String,
        @SerialName("started_at") val startedAt: String,
        @SerialName("ended_at") val endedAt: String,
        val interrupted: Boolean = false,
        val links: List<TranscriptLink> = emptyList(),
    )

    @Serializable
    data class TranscriptFinal(
        override val id: String,
        override val ts: String,
        override val meetingId: String,
        val payload: TranscriptFinalPayload,
    ) : RealtimeMessage

    @Serializable
    data class ApprovalRequestedPayload(
        @SerialName("approval_id") val approvalId: String,
        val summary: String,
        @SerialName("expires_at") val expiresAt: String,
    )

    data class ApprovalRequested(
        override val id: String,
        override val ts: String,
        override val meetingId: String,
        val payload: ApprovalRequestedPayload,
    ) : RealtimeMessage

    @Serializable
    data class ApprovalResolvedPayload(
        @SerialName("approval_id") val approvalId: String,
        val status: String,
    )

    data class ApprovalResolved(
        override val id: String,
        override val ts: String,
        override val meetingId: String,
        val payload: ApprovalResolvedPayload,
    ) : RealtimeMessage

    @Serializable
    data class AgentStatusPayload(
        @SerialName("meeting_agent_id") val meetingAgentId: String,
        val status: String,
        val error: String? = null,
    )

    data class AgentStatus(
        override val id: String,
        override val ts: String,
        override val meetingId: String,
        val payload: AgentStatusPayload,
    ) : RealtimeMessage

    @Serializable
    data class AgentActivityPayload(
        @SerialName("meeting_agent_id") val meetingAgentId: String,
        val string: String,
    )

    data class AgentActivity(
        override val id: String,
        override val ts: String,
        override val meetingId: String,
        val payload: AgentActivityPayload,
    ) : RealtimeMessage

    @Serializable
    data class MeetingNoticePayload(
        val code: String,
        val text: String,
    )

    data class MeetingNotice(
        override val id: String,
        override val meetingId: String,
        override val ts: String,
        val payload: MeetingNoticePayload,
    ) : RealtimeMessage
}
