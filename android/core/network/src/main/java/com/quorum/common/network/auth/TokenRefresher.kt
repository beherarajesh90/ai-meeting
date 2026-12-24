package com.quorum.common.network.auth
import com.quorum.core.common.result.Result

interface TokenRefresher {
    fun refresh(refreshToken: String): Result<AuthTokens>
}
