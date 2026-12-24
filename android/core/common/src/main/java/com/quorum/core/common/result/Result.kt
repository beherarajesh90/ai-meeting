package com.quorum.core.common.result

import kotlinx.coroutines.CancellationException

sealed interface Result<out T> {
    data class Success<out T>(
        val data: T,
    ) : Result<T>

    data class Error(
        val error: AppError,
    ) : Result<Nothing>
}

sealed interface AppError {
    data class Api(
        val code: String,
        val httpStatus: Int,
        val message: String? = null,
        val requestId: String? = null,
    ) : AppError

    data class Network(
        val cause: Throwable? = null,
    ) : AppError

    data class Unknown(
        val cause: Throwable? = null,
    ) : AppError
}

inline fun <T, R> Result<T>.map(transform: (T) -> R): Result<R> =
    when (this) {
        is Result.Success -> Result.Success(transform(data))
        is Result.Error -> this
    }

inline fun <T> Result<T>.onSuccess(action: (T) -> Unit): Result<T> =
    apply {
        if (this is Result.Success) action(data)
    }

inline fun <T> Result<T>.onError(action: (AppError) -> Unit): Result<T> =
    apply {
        if (this is Result.Error) action(error)
    }

fun <T> Result<T>.getOrNull(): T? = (this as? Result.Success)?.data

suspend inline fun <T> suspendRunCancellation(crossinline block: suspend () -> T): Result<T> =
    try {
        val data = block()
        Result.Success(data)
    } catch (e: CancellationException) {
        throw e
    } catch (e: Exception) {
        Result.Error(AppError.Unknown(e))
    }
