package com.core.quorum.livekit.models

sealed interface CallConnectionState {
    data object Idle : CallConnectionState

    data object Connecting : CallConnectionState

    data class Connected(
        val isPoorNetwork: Boolean = false,
    ) : CallConnectionState

    data object Reconnecting : CallConnectionState

    data class Disconnected(
        val reason: String? = null,
    ) : CallConnectionState

    data object Ended : CallConnectionState
}

enum class ParticipantRole {
    HUMAN,
    AGENT,
}

enum class AgentState(
    val raw: String,
) {
    IDLE("idle"),
    LISTENING("listening"),
    THINKING("thinking"),
    SPEAKING("speaking"),
    FAILED("failed"),
    ;

    companion object {
        fun fromRaw(value: String?): AgentState? = AgentState.entries.firstOrNull { it.raw == value }
    }
}

data class CallParticipant(
    val identity: String,
    val displayName: String,
    val role: ParticipantRole,
    val isLocal: Boolean,
    val isMuted: Boolean,
    val isVideoOn: Boolean,
    val isSpeaking: Boolean,
    val agentKey: String? = null,
    val agentState: AgentState? = null,
)

data class LocalMediaState(
    val isMicEnabled: Boolean = false,
    val isCameraEnabled: Boolean = false,
)

enum class AudioRoute {
    SPEAKER,
    EARPIECE,
    WIRED_HEADSET,
    BLUETOOTH,
}
