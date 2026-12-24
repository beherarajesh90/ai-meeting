package com.quorum.common.network.auth

import com.quorum.common.network.interceptor.isPublicUrl
import com.quorum.core.common.result.AppError
import com.quorum.core.common.result.Result
import okhttp3.Authenticator
import okhttp3.Request
import okhttp3.Response
import okhttp3.Route

class TokenRefreshAuthenticator(
    val tokenStore: TokenStore,
    val tokenRefresher: TokenRefresher,
) : Authenticator {
    private val lock = Any()

    override fun authenticate(
        route: Route?,
        response: Response,
    ): Request? {
        if (response.request.url.encodedPath
                .isPublicUrl()
        ) {
            return null
        }
        if (retryCount(response) >= 2) return null

        synchronized(lock) {
            val requestToken = response.request.header("Authorization")?.removePrefix("Bearer ")
            val currentToken = tokenStore.getAccessToken()
            if (!currentToken.isNullOrBlank() && currentToken != requestToken) {
                return response.request
                    .newBuilder()
                    .header(
                        "Authorization",
                        "Bearer $currentToken",
                    ).build()
            }
            val refreshToken =
                tokenStore.getRefreshToken() ?: run {
                    tokenStore.clearAuthTokens()
                    tokenStore.onSessionExpired()
                    return null
                }
            return when (val result = tokenRefresher.refresh(refreshToken)) {
                is Result.Success -> {
                    tokenStore.saveAuthTokens(result.data)
                    response.request
                        .newBuilder()
                        .header(
                            "Authorization",
                            "Bearer ${result.data.accessToken}",
                        ).build()
                }

                is Result.Error -> {
                    val isUnauthorized =
                        result.error is AppError.Api && (result.error as AppError.Api).httpStatus == 401
                    if (isUnauthorized) {
                        tokenStore.clearAuthTokens()
                        tokenStore.onSessionExpired()
                    }
                    null
                }
            }
        }
    }

    private fun retryCount(response: Response): Int {
        var count = 1
        var priorRequest = response.priorResponse
        while (priorRequest != null) {
            count++
            priorRequest = priorRequest.priorResponse
        }
        return count
    }
}
