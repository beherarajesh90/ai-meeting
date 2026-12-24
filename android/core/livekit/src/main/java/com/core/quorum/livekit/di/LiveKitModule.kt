package com.core.quorum.livekit.di

import com.core.quorum.livekit.message.RealtimeMessageDecoder
import com.core.quorum.livekit.session.CallSession
import com.core.quorum.livekit.session.FakeCallSession
import com.quorum.core.common.logger.Logger
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import kotlinx.serialization.json.Json
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
object LiveKitModule {

    @Provides
    @Singleton
    fun provideRealtimeMessageDecoder(
        json: Json,
        logger: Logger
    ): RealtimeMessageDecoder = RealtimeMessageDecoder(json, logger)

    @Provides
    @Singleton
    fun provideCallSession(): CallSession = FakeCallSession()

}
