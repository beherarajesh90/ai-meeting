package com.quorum.di

import android.util.Log
import com.quorum.BuildConfig
import com.quorum.core.common.clock.Clock
import com.quorum.core.common.clock.SystemClock
import com.quorum.core.common.dispatcher.DefaultDispatchProvider
import com.quorum.core.common.dispatcher.DispatchProvider
import com.quorum.core.common.logger.Logger
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import javax.inject.Singleton

@Module
@InstallIn(SingletonComponent::class)
class CommonModule {
    @Provides
    @Singleton
    fun provideDispatchProvider(): DispatchProvider = DefaultDispatchProvider()

    @Provides
    @Singleton
    fun provideClock(): Clock = SystemClock()

    @Provides
    @Singleton
    fun provideLogger(): Logger = if (BuildConfig.DEBUG) AndroidLogger else NoOpLogger
}

private object AndroidLogger : Logger {
    override fun d(
        tag: String,
        message: String,
    ) {
        Log.d(tag, message)
    }

    override fun i(
        tag: String,
        message: String,
    ) {
        Log.i(tag, message)
    }

    override fun w(
        tag: String,
        message: String,
        error: Throwable?,
    ) {
        Log.w(tag, message, error)
    }

    override fun e(
        tag: String,
        message: String,
        error: Throwable?,
    ) {
        Log.e(tag, message, error)
    }
}

private object NoOpLogger : Logger {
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
    ) = Unit

    override fun e(
        tag: String,
        message: String,
        error: Throwable?,
    ) = Unit
}
