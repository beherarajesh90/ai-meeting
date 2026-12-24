package com.core.quorum.livekit.message

import com.quorum.core.common.logger.Logger
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.decodeFromJsonElement

class RealtimeMessageDecoder(
    private val json: Json,
    private val logger: Logger,
) {
    fun decode(
        senderIdentity: String? = null,
        currentMeetingId: String,
        rawJson: String,
    ): RealtimeMessage? {
        if (!senderIdentity.isTrustedSender()) return null

        val envelope =
            try {
                json.decodeFromString<RealtimeEnvelope>(rawJson)
            } catch (e: Exception) {
                logger.w(TAG, "Dropped malformed realtime Message")
                return null
            }

        if (envelope.meetingId != currentMeetingId) return null
        return try {
            when (envelope.type) {
                "transcript.partial" ->
                    RealtimeMessage.TranscriptPartial(
                        id = envelope.id,
                        ts = envelope.ts,
                        meetingId = envelope.meetingId,
                        payload = json.decodeFromJsonElement(envelope.payload),
                    )

                "transcript.final" ->
                    RealtimeMessage.TranscriptFinal(
                        id = envelope.id,
                        ts = envelope.ts,
                        meetingId = envelope.meetingId,
                        payload = json.decodeFromJsonElement(envelope.payload),
                    )

                "approval.requested" ->
                    RealtimeMessage.ApprovalRequested(
                        id = envelope.id,
                        ts = envelope.ts,
                        meetingId = envelope.meetingId,
                        payload = json.decodeFromJsonElement(envelope.payload),
                    )

                "approval.resolved" ->
                    RealtimeMessage.ApprovalResolved(
                        id = envelope.id,
                        ts = envelope.ts,
                        meetingId = envelope.meetingId,
                        payload = json.decodeFromJsonElement(envelope.payload),
                    )

                "agent.status" ->
                    RealtimeMessage.AgentStatus(
                        id = envelope.id,
                        ts = envelope.ts,
                        meetingId = envelope.meetingId,
                        payload = json.decodeFromJsonElement(envelope.payload),
                    )

                "agent.activity" ->
                    RealtimeMessage.AgentActivity(
                        id = envelope.id,
                        ts = envelope.ts,
                        meetingId = envelope.meetingId,
                        payload = json.decodeFromJsonElement(envelope.payload),
                    )

                "meeting.notice" ->
                    RealtimeMessage.MeetingNotice(
                        id = envelope.id,
                        ts = envelope.ts,
                        meetingId = envelope.meetingId,
                        payload = json.decodeFromJsonElement(envelope.payload),
                    )

                else -> null // unknown types are ignored silently per contract
            }
        } catch (e: Exception) {
            logger.w(TAG, "Dropped invalid payload for type = ${envelope.type}")
            return null
        }
    }

    private fun String?.isTrustedSender(): Boolean = this != null && (startsWith("agent_") || startsWith("hub_"))

    private companion object {
        const val TAG = "RealtimeMessageDecoder"
    }
}
