package com.quorum.common.network.interceptor

import com.quorum.common.network.auth.TokenStore
import okhttp3.Interceptor
import okhttp3.Response

class AuthInterceptor(
    val tokenStore: TokenStore,
) : Interceptor {
    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        if (request.url.encodedPath.isPublicUrl()) {
            return chain.proceed(request = request)
        }

        val token = tokenStore.getAccessToken()
        val updated =
            if (token.isNullOrBlank()) {
                request
            } else {
                request
                    .newBuilder()
                    .addHeader("Authorization", "Bearer $token")
                    .build()
            }
        return chain.proceed(request = updated)
    }
}

fun String.isPublicUrl(): Boolean =
    endsWith("/auth/register") ||
        endsWith("/auth/login") ||
        endsWith("/auth/refresh") ||
        endsWith("/health")
