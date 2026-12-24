package com.quorum.common.network.auth

import com.quorum.common.network.interceptor.AuthInterceptor
import com.quorum.core.common.result.AppError
import com.quorum.core.common.result.Result
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.IOException

class TokenRefreshAuthenticatorTest {
    private lateinit var server: MockWebServer

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
    }

    @After
    fun tearDown() {
        server.shutdown()
    }

    @Test
    fun `successful refresh retries with Authorization header and saves new tokens`() {
        val store = FakeTokenStore(accessToken = "old-access", refreshToken = "old-refresh")
        var refreshCalls = 0
        val refresher =
            object : TokenRefresher {
                override fun refresh(refreshToken: String): Result<AuthTokens> {
                    refreshCalls++
                    assertEquals("old-refresh", refreshToken)
                    return Result.Success(AuthTokens(accessToken = "new-access", refreshToken = "new-refresh"))
                }
            }

        server.enqueue(MockResponse().setResponseCode(401))
        server.enqueue(MockResponse().setResponseCode(200).setBody("""{"ok":true}"""))

        val client = createClient(store, refresher)
        val response = client.newCall(Request.Builder().url(server.url("/api/v1/meetings")).build()).execute()

        assertEquals(200, response.code)
        assertEquals(1, refreshCalls)
        assertEquals("new-access", store.getAccessToken())
        assertEquals("new-refresh", store.getRefreshToken())
        assertEquals(0, store.sessionExpiredCalls)

        val firstRequest = server.takeRequest()
        val retryRequest = server.takeRequest()
        assertEquals("Bearer old-access", firstRequest.getHeader("Authorization"))
        assertEquals("Bearer new-access", retryRequest.getHeader("Authorization"))
        assertNull(retryRequest.getHeader("Authentication"))
    }

    @Test
    fun `two 401 responses in a row stop retrying`() {
        val store = FakeTokenStore(accessToken = "old-access", refreshToken = "old-refresh")
        var refreshCalls = 0
        val refresher =
            object : TokenRefresher {
                override fun refresh(refreshToken: String): Result<AuthTokens> {
                    refreshCalls++
                    return Result.Success(AuthTokens(accessToken = "new-access", refreshToken = "new-refresh"))
                }
            }

        server.enqueue(MockResponse().setResponseCode(401))
        server.enqueue(MockResponse().setResponseCode(401))

        val client = createClient(store, refresher)
        val response = client.newCall(Request.Builder().url(server.url("/api/v1/meetings")).build()).execute()

        assertEquals(401, response.code)
        assertEquals(1, refreshCalls)
        assertEquals(2, server.requestCount)
    }

    @Test
    fun `network error during refresh keeps tokens and does not expire session`() {
        val store = FakeTokenStore(accessToken = "old-access", refreshToken = "old-refresh")
        val refresher =
            object : TokenRefresher {
                override fun refresh(refreshToken: String): Result<AuthTokens> =
                    Result.Error(AppError.Network(IOException("timeout")))
            }

        server.enqueue(MockResponse().setResponseCode(401))

        val client = createClient(store, refresher)
        val response = client.newCall(Request.Builder().url(server.url("/api/v1/meetings")).build()).execute()

        assertEquals(401, response.code)
        assertEquals("old-access", store.getAccessToken())
        assertEquals("old-refresh", store.getRefreshToken())
        assertEquals(0, store.clearCalls)
        assertEquals(0, store.sessionExpiredCalls)
    }

    @Test
    fun `401 from refresh clears tokens and expires session`() {
        val store = FakeTokenStore(accessToken = "old-access", refreshToken = "old-refresh")
        val refresher =
            object : TokenRefresher {
                override fun refresh(refreshToken: String): Result<AuthTokens> =
                    Result.Error(AppError.Api(code = "token_expired", httpStatus = 401))
            }

        server.enqueue(MockResponse().setResponseCode(401))

        val client = createClient(store, refresher)
        val response = client.newCall(Request.Builder().url(server.url("/api/v1/meetings")).build()).execute()

        assertEquals(401, response.code)
        assertNull(store.getAccessToken())
        assertNull(store.getRefreshToken())
        assertTrue(store.clearCalls == 1)
        assertEquals(1, store.sessionExpiredCalls)
    }

    private fun createClient(
        store: TokenStore,
        refresher: TokenRefresher,
    ): OkHttpClient =
        OkHttpClient
            .Builder()
            .addInterceptor(AuthInterceptor(store))
            .authenticator(TokenRefreshAuthenticator(store, refresher))
            .build()

    private class FakeTokenStore(
        private var accessToken: String?,
        private var refreshToken: String?,
    ) : TokenStore {
        var clearCalls: Int = 0
        var sessionExpiredCalls: Int = 0

        override fun getAccessToken(): String? = accessToken

        override fun getRefreshToken(): String? = refreshToken

        override fun saveAuthTokens(token: AuthTokens) {
            accessToken = token.accessToken
            refreshToken = token.refreshToken
        }

        override fun clearAuthTokens() {
            clearCalls++
            accessToken = null
            refreshToken = null
        }

        override fun onSessionExpired() {
            sessionExpiredCalls++
        }
    }
}
