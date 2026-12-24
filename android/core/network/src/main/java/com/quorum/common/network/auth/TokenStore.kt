package com.quorum.common.network.auth

data class AuthTokens(
    val accessToken: String,
    val refreshToken: String,
    val accessExpiresAt: String? = null,
)

interface TokenStore {
    fun getAccessToken(): String?

    fun getRefreshToken(): String?

    fun saveAuthTokens(token: AuthTokens)

    fun clearAuthTokens()

    fun onSessionExpired() // informs the app side to logout and relogin
}
