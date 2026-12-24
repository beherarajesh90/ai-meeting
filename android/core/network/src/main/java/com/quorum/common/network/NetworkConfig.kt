package com.quorum.common.network

data class NetworkConfig(
    val baseUrl: String,
    val connectionTimeoutSeconds: Long = 15,
    val readTimeoutSeconds: Long = 30,
    val writeTimeoutSeconds: Long = 30,
)
