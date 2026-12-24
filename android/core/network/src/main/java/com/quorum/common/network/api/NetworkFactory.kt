package com.quorum.common.network.api

import com.quorum.common.network.NetworkConfig
import com.quorum.common.network.auth.TokenRefreshAuthenticator
import com.quorum.common.network.auth.TokenRefresher
import com.quorum.common.network.auth.TokenStore
import com.quorum.common.network.interceptor.AuthInterceptor
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory
import java.util.concurrent.TimeUnit

class NetworkFactory {
    fun createLoggingInterceptor(isDebug: Boolean): HttpLoggingInterceptor =
        HttpLoggingInterceptor().apply {
            level =
                if (isDebug) {
                    HttpLoggingInterceptor.Level.BASIC
                } else {
                    HttpLoggingInterceptor.Level.NONE
                }
            redactHeader("Authorization")
        }

    fun createPlainClient(
        config: NetworkConfig,
        loggingInterceptor: HttpLoggingInterceptor,
    ): OkHttpClient =
        OkHttpClient
            .Builder()
            .connectTimeout(config.connectionTimeoutSeconds, TimeUnit.SECONDS)
            .readTimeout(config.readTimeoutSeconds, TimeUnit.SECONDS)
            .writeTimeout(config.writeTimeoutSeconds, TimeUnit.SECONDS)
            .addInterceptor(loggingInterceptor)
            .build()

    fun createAuthenticateClient(
        plainClient: OkHttpClient,
        tokenStore: TokenStore,
        tokenRefresher: TokenRefresher,
    ): OkHttpClient =
        plainClient
            .newBuilder()
            .addInterceptor(AuthInterceptor(tokenStore = tokenStore))
            .authenticator(TokenRefreshAuthenticator(tokenStore, tokenRefresher))
            .build()

    fun createRetrofit(
        baseUrl: String,
        client: OkHttpClient,
        json: Json,
    ): Retrofit =
        Retrofit
            .Builder()
            .baseUrl(baseUrl)
            .client(client)
            .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
            .build()
}
