package com.quorum.core.common.logger

interface Logger {
    fun d(
        tag: String,
        message: String,
    )

    fun i(
        tag: String,
        message: String,
    )

    fun w(
        tag: String,
        message: String,
        error: Throwable? = null,
    )

    fun e(
        tag: String,
        message: String,
        error: Throwable? = null,
    )
}
