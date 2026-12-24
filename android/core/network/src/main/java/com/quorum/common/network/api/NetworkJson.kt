package com.quorum.common.network.api

import kotlinx.serialization.json.Json

fun createNetworkJson(): Json =
    Json {
        ignoreUnknownKeys = true
        explicitNulls = true
        coerceInputValues = true
    }
