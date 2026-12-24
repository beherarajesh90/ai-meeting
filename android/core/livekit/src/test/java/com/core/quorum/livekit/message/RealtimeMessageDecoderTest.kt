package com.core.quorum.livekit.message

import com.quorum.core.common.logger.Logger
import kotlinx.serialization.json.Json
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class RealtimeMessageDecoderTest {
    private lateinit var logger: RecordingLogger
    private lateinit var decoder: RealtimeMessageDecoder

    private val json =
        Json {
            ignoreUnknownKeys = true
            explicitNulls = true
            coerceInputValues = true
        }

    @Before
    fun setUp() {
        logger = RecordingLogger()
        decoder = RealtimeMessageDecoder(json = json, logger = logger)
    }

    @Test
    fun `drops message when sender is null or untrusted`() {
        val raw =
            envelope(
                type = "meeting.notice",
                payload = """{"code":"info","text":"hello"}""",
            )

        assertNull(decoder.decode(senderIdentity = null, currentMeetingId = MEETING_ID, rawJson = raw))
        assertNull(decoder.decode(senderIdentity = "user_1", currentMeetingId = MEETING_ID, rawJson = raw))
        assertNull(decoder.decode(senderIdentity = "my_agent_1", currentMeetingId = MEETING_ID, rawJson = raw))
        assertNull(decoder.decode(senderIdentity = "other_hub_1", currentMeetingId = MEETING_ID, rawJson = raw))
        assertTrue(logger.warnings.isEmpty())
    }

    @Test
    fun `accepts messages from agent_ and hub_ senders`() {
        val raw =
            envelope(
                type = "meeting.notice",
                payload = """{"code":"info","text":"hello"}""",
            )

        val fromAgent = decoder.decode(senderIdentity = "agent_1", currentMeetingId = MEETING_ID, rawJson = raw)
        val fromHub = decoder.decode(senderIdentity = "hub_1", currentMeetingId = MEETING_ID, rawJson = raw)

        assertTrue(fromAgent is RealtimeMessage.MeetingNotice)
        assertTrue(fromHub is RealtimeMessage.MeetingNotice)
        assertTrue(logger.warnings.isEmpty())
    }

    @Test
    fun `drops malformed json and logs warning`() {
        val result =
            decoder.decode(
                senderIdentity = AGENT_SENDER,
                currentMeetingId = MEETING_ID,
                rawJson = "{not valid json",
            )

        assertNull(result)
        assertEquals(1, logger.warnings.size)
        assertEquals(DECODER_TAG, logger.warnings.single().tag)
    }

    @Test
    fun `drops envelope missing required fields and logs warning`() {
        val raw = """{"v":1,"type":"meeting.notice","id":"msg-1","payload":{}}"""

        val result =
            decoder.decode(
                senderIdentity = AGENT_SENDER,
                currentMeetingId = MEETING_ID,
                rawJson = raw,
            )

        assertNull(result)
        assertEquals(1, logger.warnings.size)
        assertEquals(DECODER_TAG, logger.warnings.single().tag)
    }

    @Test
    fun `drops message for different meeting id without logging warning`() {
        val raw =
            envelope(
                meetingId = "other-meeting",
                type = "meeting.notice",
                payload = """{"code":"info","text":"hello"}""",
            )

        val result =
            decoder.decode(
                senderIdentity = AGENT_SENDER,
                currentMeetingId = MEETING_ID,
                rawJson = raw,
            )

        assertNull(result)
        assertTrue(logger.warnings.isEmpty())
    }

    @Test
    fun `ignores unknown message type silently`() {
        val raw =
            envelope(
                type = "future.event",
                payload = """{"foo":"bar"}""",
            )

        val result =
            decoder.decode(
                senderIdentity = AGENT_SENDER,
                currentMeetingId = MEETING_ID,
                rawJson = raw,
            )

        assertNull(result)
        assertTrue(logger.warnings.isEmpty())
    }

    @Test
    fun `drops known message type with invalid payload and logs warning`() {
        val raw =
            envelope(
                type = "transcript.partial",
                payload = """{"text":"missing required fields"}""",
            )

        val result =
            decoder.decode(
                senderIdentity = AGENT_SENDER,
                currentMeetingId = MEETING_ID,
                rawJson = raw,
            )

        assertNull(result)
        assertEquals(1, logger.warnings.size)
        assertEquals(DECODER_TAG, logger.warnings.single().tag)
        assertTrue(
            logger.warnings
                .single()
                .message
                .contains("transcript.partial"),
        )
    }

    @Test
    fun `decodes transcript partial message`() {
        val raw =
            envelope(
                type = "transcript.partial",
                payload =
                    """
                    {
                        "segment_key": "seg-1",
                        "speaker_kind": "human",
                        "speaker_id": "u-1",
                        "speaker_name": "Alice",
                        "text": "Hello wor"
                    }
                    """.trimIndent(),
            )

        val result = decoder.decode(AGENT_SENDER, MEETING_ID, raw)

        assertEquals(
            RealtimeMessage.TranscriptPartial(
                id = MESSAGE_ID,
                ts = TIMESTAMP,
                meetingId = MEETING_ID,
                payload =
                    RealtimeMessage.TranscriptPartialPayload(
                        segmentKey = "seg-1",
                        speakerKind = "human",
                        speakerId = "u-1",
                        speakerName = "Alice",
                        text = "Hello wor",
                    ),
            ),
            result,
        )
    }

    @Test
    fun `decodes transcript final message with default optional fields`() {
        val raw =
            envelope(
                type = "transcript.final",
                payload =
                    """
                    {
                        "segment_key": "seg-1",
                        "seq": 42,
                        "speaker_kind": "agent",
                        "speaker_id": "a-1",
                        "speaker_name": "Quorum",
                        "text": "Hello world",
                        "started_at": "2026-12-24T10:00:00Z",
                        "ended_at": "2026-12-24T10:00:02Z"
                    }
                    """.trimIndent(),
            )

        val result = decoder.decode(AGENT_SENDER, MEETING_ID, raw)

        assertEquals(
            RealtimeMessage.TranscriptFinal(
                id = MESSAGE_ID,
                ts = TIMESTAMP,
                meetingId = MEETING_ID,
                payload =
                    RealtimeMessage.TranscriptFinalPayload(
                        segmentKey = "seg-1",
                        seq = 42L,
                        speakerKind = "agent",
                        speakerId = "a-1",
                        speakerName = "Quorum",
                        text = "Hello world",
                        startedAt = "2026-12-24T10:00:00Z",
                        endedAt = "2026-12-24T10:00:02Z",
                        interrupted = false,
                        links = emptyList(),
                    ),
            ),
            result,
        )
    }

    @Test
    fun `decodes transcript final message with links and interrupted flag`() {
        val raw =
            envelope(
                type = "transcript.final",
                payload =
                    """
                    {
                        "segment_key": "seg-2",
                        "seq": 43,
                        "speaker_kind": "agent",
                        "speaker_id": "a-1",
                        "speaker_name": "Quorum",
                        "text": "See docs",
                        "started_at": "2026-12-24T10:01:00Z",
                        "ended_at": "2026-12-24T10:01:03Z",
                        "interrupted": true,
                        "links": [{"title": "Spec", "url": "https://example.com/spec"}]
                    }
                    """.trimIndent(),
            )

        val result = decoder.decode(AGENT_SENDER, MEETING_ID, raw)

        assertEquals(
            RealtimeMessage.TranscriptFinal(
                id = MESSAGE_ID,
                ts = TIMESTAMP,
                meetingId = MEETING_ID,
                payload =
                    RealtimeMessage.TranscriptFinalPayload(
                        segmentKey = "seg-2",
                        seq = 43L,
                        speakerKind = "agent",
                        speakerId = "a-1",
                        speakerName = "Quorum",
                        text = "See docs",
                        startedAt = "2026-12-24T10:01:00Z",
                        endedAt = "2026-12-24T10:01:03Z",
                        interrupted = true,
                        links = listOf(TranscriptLink(title = "Spec", url = "https://example.com/spec")),
                    ),
            ),
            result,
        )
    }

    @Test
    fun `decodes approval requested message`() {
        val raw =
            envelope(
                type = "approval.requested",
                payload =
                    """
                    {
                        "approval_id": "apr-1",
                        "summary": "Send summary email",
                        "expires_at": "2026-12-24T10:05:00Z"
                    }
                    """.trimIndent(),
            )

        val result = decoder.decode(HUB_SENDER, MEETING_ID, raw)

        assertEquals(
            RealtimeMessage.ApprovalRequested(
                id = MESSAGE_ID,
                ts = TIMESTAMP,
                meetingId = MEETING_ID,
                payload =
                    RealtimeMessage.ApprovalRequestedPayload(
                        approvalId = "apr-1",
                        summary = "Send summary email",
                        expiresAt = "2026-12-24T10:05:00Z",
                    ),
            ),
            result,
        )
    }

    @Test
    fun `decodes approval resolved message`() {
        val raw =
            envelope(
                type = "approval.resolved",
                payload = """{"approval_id":"apr-1","status":"approved"}""",
            )

        val result = decoder.decode(HUB_SENDER, MEETING_ID, raw)

        assertEquals(
            RealtimeMessage.ApprovalResolved(
                id = MESSAGE_ID,
                ts = TIMESTAMP,
                meetingId = MEETING_ID,
                payload =
                    RealtimeMessage.ApprovalResolvedPayload(
                        approvalId = "apr-1",
                        status = "approved",
                    ),
            ),
            result,
        )
    }

    @Test
    fun `decodes agent status message with and without error`() {
        val withoutError =
            envelope(
                type = "agent.status",
                payload = """{"meeting_agent_id":"ma-1","status":"listening"}""",
            )
        val withError =
            envelope(
                type = "agent.status",
                payload = """{"meeting_agent_id":"ma-1","status":"failed","error":"timeout"}""",
            )

        assertEquals(
            RealtimeMessage.AgentStatus(
                id = MESSAGE_ID,
                ts = TIMESTAMP,
                meetingId = MEETING_ID,
                payload =
                    RealtimeMessage.AgentStatusPayload(
                        meetingAgentId = "ma-1",
                        status = "listening",
                        error = null,
                    ),
            ),
            decoder.decode(AGENT_SENDER, MEETING_ID, withoutError),
        )
        assertEquals(
            RealtimeMessage.AgentStatus(
                id = MESSAGE_ID,
                ts = TIMESTAMP,
                meetingId = MEETING_ID,
                payload =
                    RealtimeMessage.AgentStatusPayload(
                        meetingAgentId = "ma-1",
                        status = "failed",
                        error = "timeout",
                    ),
            ),
            decoder.decode(AGENT_SENDER, MEETING_ID, withError),
        )
    }

    @Test
    fun `decodes agent activity message`() {
        val raw =
            envelope(
                type = "agent.activity",
                payload = """{"meeting_agent_id":"ma-1","string":"Searching docs"}""",
            )

        val result = decoder.decode(AGENT_SENDER, MEETING_ID, raw)

        assertEquals(
            RealtimeMessage.AgentActivity(
                id = MESSAGE_ID,
                ts = TIMESTAMP,
                meetingId = MEETING_ID,
                payload =
                    RealtimeMessage.AgentActivityPayload(
                        meetingAgentId = "ma-1",
                        string = "Searching docs",
                    ),
            ),
            result,
        )
    }

    @Test
    fun `decodes meeting notice message`() {
        val raw =
            envelope(
                type = "meeting.notice",
                payload = """{"code":"recording_started","text":"Recording is now active"}""",
            )

        val result = decoder.decode(HUB_SENDER, MEETING_ID, raw)

        assertEquals(
            RealtimeMessage.MeetingNotice(
                id = MESSAGE_ID,
                meetingId = MEETING_ID,
                ts = TIMESTAMP,
                payload =
                    RealtimeMessage.MeetingNoticePayload(
                        code = "recording_started",
                        text = "Recording is now active",
                    ),
            ),
            result,
        )
    }

    @Test
    fun `ignores unknown fields in envelope and payload`() {
        val raw =
            """
            {
                "v": 1,
                "type": "meeting.notice",
                "id": "$MESSAGE_ID",
                "ts": "$TIMESTAMP",
                "meeting_id": "$MEETING_ID",
                "extra_envelope_field": true,
                "payload": {
                    "code": "info",
                    "text": "hello",
                    "extra_payload_field": 123
                }
            }
            """.trimIndent()

        val result = decoder.decode(HUB_SENDER, MEETING_ID, raw)

        assertEquals(
            RealtimeMessage.MeetingNotice(
                id = MESSAGE_ID,
                meetingId = MEETING_ID,
                ts = TIMESTAMP,
                payload =
                    RealtimeMessage.MeetingNoticePayload(
                        code = "info",
                        text = "hello",
                    ),
            ),
            result,
        )
    }

    private fun envelope(
        type: String,
        payload: String,
        id: String = MESSAGE_ID,
        ts: String = TIMESTAMP,
        meetingId: String = MEETING_ID,
        v: Int = 1,
    ): String =
        """
        {
            "v": $v,
            "type": "$type",
            "id": "$id",
            "ts": "$ts",
            "meeting_id": "$meetingId",
            "payload": $payload
        }
        """.trimIndent()

    private class RecordingLogger : Logger {
        data class Warning(
            val tag: String,
            val message: String,
            val error: Throwable?,
        )

        val warnings = mutableListOf<Warning>()

        override fun d(
            tag: String,
            message: String,
        ) = Unit

        override fun i(
            tag: String,
            message: String,
        ) = Unit

        override fun w(
            tag: String,
            message: String,
            error: Throwable?,
        ) {
            warnings += Warning(tag, message, error)
        }

        override fun e(
            tag: String,
            message: String,
            error: Throwable?,
        ) = Unit
    }

    private companion object {
        const val DECODER_TAG = "RealtimeMessageDecoder"
        const val AGENT_SENDER = "agent_1"
        const val HUB_SENDER = "hub_1"
        const val MEETING_ID = "meeting-123"
        const val MESSAGE_ID = "msg-1"
        const val TIMESTAMP = "2026-12-24T10:00:00Z"
    }
}
