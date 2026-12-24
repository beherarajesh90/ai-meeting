package com.quorum.di

import com.quorum.BuildConfig
import com.quorum.common.network.NetworkConfig
import com.quorum.common.network.api.NetworkFactory
import com.quorum.common.network.api.createNetworkJson
import com.quorum.common.network.auth.AuthTokens
import com.quorum.common.network.auth.TokenRefresher
import com.quorum.common.network.auth.TokenStore
import com.quorum.core.common.result.AppError
import com.quorum.core.common.result.Result
import dagger.Module
import dagger.Provides
import dagger.hilt.InstallIn
import dagger.hilt.components.SingletonComponent
import kotlinx.serialization.json.Json
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.Retrofit
import javax.inject.Qualifier
import javax.inject.Singleton

@Qualifier
@Retention(AnnotationRetention.BINARY)
annotation class PlainClient

@Qualifier
@Retention(AnnotationRetention.BINARY)
annotation class AuthClient

@Module
@InstallIn(SingletonComponent::class)
object NetworkModule {
    @Provides
    @Singleton
    fun providesNetworkConfig(): NetworkConfig =
        NetworkConfig(
            // Host root only: generated OpenAPI paths already include api/v1/.
            baseUrl = if (BuildConfig.DEBUG) "http://10.0.2.2:8000/" else "https://api.example.com/",
        )

    @Provides
    @Singleton
    fun provideNetworkFactory(): NetworkFactory = NetworkFactory()

    @Provides
    @Singleton
    fun provideJson(): Json = createNetworkJson()

    @Provides
    @Singleton
    fun provideLoggingInterceptor(factory: NetworkFactory) = factory.createLoggingInterceptor(BuildConfig.DEBUG)

    @Provides
    @Singleton
    @PlainClient
    fun providePlainOkHttpClient(
        factory: NetworkFactory,
        config: NetworkConfig,
        interceptor: HttpLoggingInterceptor,
    ): OkHttpClient = factory.createPlainClient(config, interceptor)

    @Provides
    @Singleton
    @AuthClient
    fun provideAuthOkHttpClient(
        factory: NetworkFactory,
        @PlainClient plainClient: OkHttpClient,
        tokenStore: TokenStore,
        tokenRefresher: TokenRefresher,
    ): OkHttpClient = factory.createAuthenticateClient(plainClient, tokenStore, tokenRefresher)

    @Provides
    @Singleton
    @PlainClient
    fun providePlainRetrofit(
        factory: NetworkFactory,
        config: NetworkConfig,
        @PlainClient client: OkHttpClient,
        json: Json,
    ): Retrofit = factory.createRetrofit(config.baseUrl, client, json)

    @Provides
    @Singleton
    @AuthClient
    fun provideAuthRetrofit(
        factory: NetworkFactory,
        config: NetworkConfig,
        @AuthClient client: OkHttpClient,
        json: Json,
    ): Retrofit = factory.createRetrofit(config.baseUrl, client, json)

//    temp one before change can be removed after auth is implemented
// Temporary — replace with real bindings in :feature:auth
    @Provides
    @Singleton
    fun provideTokenStore(): TokenStore =
        object : TokenStore {
            override fun getAccessToken(): String? = null

            override fun getRefreshToken(): String? = null

            override fun saveAuthTokens(token: AuthTokens) = Unit

            override fun clearAuthTokens() = Unit

            override fun onSessionExpired() = Unit
        }

    @Provides
    @Singleton
    fun provideTokenRefresher(): TokenRefresher =
        object : TokenRefresher {
            override fun refresh(refreshToken: String): Result<AuthTokens> =
                Result.Error(AppError.Unknown(IllegalStateException("TokenRefresher not implemented yet")))
        }
}
