package com.quorum.common.network.api

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test
import retrofit2.HttpException
import retrofit2.Response
import java.io.File

class SafeApiTest {
    private val json = createNetworkJson()
    private val examplesDir = File("../../../contracts/examples")

    @Test
    fun `toApiError decodes contract error example`() {
        val file = examplesDir.resolve("error.example.json")
        check(file.exists()) { "Missing contract example: ${file.absolutePath}" }

        val errorBody = file.readText().toResponseBody("application/json".toMediaType())
        val exception = HttpException(Response.error<Unit>(404, errorBody))

        val result = exception.toApiError(json)

        assertEquals("meeting_not_found", result.code)
        assertEquals(404, result.httpStatus)
        assertNotNull(result.message)
        assertNotNull(result.requestId)
    }
}
