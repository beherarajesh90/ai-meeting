package com.core.quorum.livekit.session

import com.core.quorum.livekit.message.RealtimeMessage
import com.core.quorum.livekit.models.AudioRoute
import com.core.quorum.livekit.models.CallConnectionState
import com.core.quorum.livekit.models.CallParticipant
import com.core.quorum.livekit.models.LocalMediaState
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asSharedFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update

class FakeCallSession : CallSession {
    private val _connectionState = MutableStateFlow<CallConnectionState>(CallConnectionState.Idle)
    override val connectionState: StateFlow<CallConnectionState> = _connectionState.asStateFlow()

    private val _participants = MutableStateFlow<List<CallParticipant>>(emptyList())
    override val participants: StateFlow<List<CallParticipant>> = _participants.asStateFlow()

    private val _localMediaState = MutableStateFlow(LocalMediaState())
    override val localMediaState: StateFlow<LocalMediaState> = _localMediaState.asStateFlow()

    private val _audioRoute = MutableStateFlow(AudioRoute.SPEAKER)
    override val audioRoute: StateFlow<AudioRoute> = _audioRoute.asStateFlow()

    private val _messages = MutableSharedFlow<RealtimeMessage>(extraBufferCapacity = 64)
    override val messages: Flow<RealtimeMessage> = _messages.asSharedFlow()

    override suspend fun connect(config: CallConnectConfig) {
        _connectionState.value = CallConnectionState.Connecting
        _localMediaState.value =
            LocalMediaState(
                isMicEnabled = config.startWithMicEnabled,
                isCameraEnabled = config.startWithCameraEnabled,
            )
        _connectionState.value = CallConnectionState.Connected()
    }

    override suspend fun disconnect() {
        _connectionState.value = CallConnectionState.Disconnected(reason = "user_left")
        _participants.value = emptyList()
    }

    override suspend fun setMicEnabled(enabled: Boolean) {
        _localMediaState.update { it.copy(isMicEnabled = enabled) }
    }

    override suspend fun setCameraEnabled(enabled: Boolean) {
        _localMediaState.update { it.copy(isCameraEnabled = enabled) }
    }

    override suspend fun selectAudioRoute(route: AudioRoute) {
        _audioRoute.value = route
    }

    // Helpers for tests & fake mode:
    fun emitConnectionState(state: CallConnectionState) {
        _connectionState.value = state
    }

    fun emitParticipants(items: List<CallParticipant>) {
        _participants.value = items
    }

    suspend fun emitMessage(message: RealtimeMessage) {
        _messages.emit(message)
    }
}
