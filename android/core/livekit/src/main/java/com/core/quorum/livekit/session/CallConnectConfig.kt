package com.core.quorum.livekit.session

import com.core.quorum.livekit.message.RealtimeMessage
import com.core.quorum.livekit.models.AudioRoute
import com.core.quorum.livekit.models.CallConnectionState
import com.core.quorum.livekit.models.CallParticipant
import com.core.quorum.livekit.models.LocalMediaState
import io.livekit.android.room.ConnectionState
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.StateFlow

data class CallConnectConfig (
    val meetingId: String,
    val liveKitUrl:String,
    val token:String,
    val startWithMicEnabled: Boolean = false,
    val startWithCameraEnabled: Boolean = false
)

interface CallSession {
    val connectionState: StateFlow<CallConnectionState>
    val participants : StateFlow<List<CallParticipant>>
    val localMediaState: StateFlow<LocalMediaState>
    val audioRoute: StateFlow<AudioRoute>
    val messages: Flow<RealtimeMessage>

    suspend fun connect(config: CallConnectConfig)
    suspend fun disconnect()
    suspend fun setCameraEnabled(enabled: Boolean)
    suspend fun setMicEnabled(enabled:Boolean)
    suspend fun selectAudioRoute(audioRoute: AudioRoute)
}
