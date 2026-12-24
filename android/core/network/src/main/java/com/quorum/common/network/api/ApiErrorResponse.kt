package com.quorum.common.network.api

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonObject

@Serializable
data class ApiErrorResponse(
    val errorBody: ApiErrorBody,
)

@Serializable
data class ApiErrorBody(
    val code: Int,
    val message: String? = null,
    val details: JsonObject? = null,
    @SerialName("request_id") val requestId: String? = null,
)
