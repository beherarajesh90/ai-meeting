package com.quorum.common.network.api

import com.quorum.common.network.generated.model.ErrorResponse
import com.quorum.core.common.result.AppError
import com.quorum.core.common.result.Result
import kotlinx.coroutines.CancellationException
import kotlinx.serialization.json.Json
import okio.IOException
import retrofit2.HttpException

suspend inline fun <T> safeApiCall(
    json: Json,
    crossinline block: suspend () -> T,
): Result<T> =
    try {
        Result.Success(block())
    } catch (e: CancellationException) {
        throw e
    } catch (e: HttpException) {
        Result.Error(e.toApiError(json))
    } catch (e: IOException) {
        Result.Error(AppError.Network(e))
    } catch (e: Exception) {
        Result.Error(AppError.Unknown(e))
    }

fun HttpException.toApiError(json: Json): AppError.Api {
    val rawBody =
        try {
            response()?.errorBody()?.string()
        } catch (_: Exception) {
            null
        }

    val parsed =
        rawBody?.let {
            try {
                json.decodeFromString<ErrorResponse>(it).error
            } catch (_: Exception) {
                null
            }
        }

    return AppError.Api(
        code = parsed?.code ?: "http_${code()}",
        httpStatus = code(),
        message = parsed?.message ?: message(),
        requestId = parsed?.requestId,
    )
}
