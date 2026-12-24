package com.quorum.common.network.generated

import com.quorum.common.network.generated.infrastructure.Serializer
import com.quorum.common.network.generated.model.AuthResponse
import com.quorum.common.network.generated.model.ErrorResponse
import com.quorum.common.network.generated.model.JoinToken
import com.quorum.common.network.generated.model.Meeting
import com.quorum.common.network.generated.model.MeetingList
import com.quorum.common.network.generated.model.RefreshResponse
import com.quorum.common.network.generated.model.User
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Test
import java.io.File

class ContractExamplesTest {
    private val json = Serializer.kotlinxSerializationJson
    private val examplesDir = File("../../../contracts/examples")

    private fun readExample(name: String): String {
        val file = examplesDir.resolve(name)
        check(file.exists()) { "Missing contract example: ${file.absolutePath}" }
        return file.readText()
    }

    @Test
    fun decodesAuthExamples() {
        val register = json.decodeFromString<AuthResponse>(readExample("auth.register.201.json"))
        val login = json.decodeFromString<AuthResponse>(readExample("auth.login.200.json"))
        val refresh = json.decodeFromString<RefreshResponse>(readExample("auth.refresh.200.json"))
        val me = json.decodeFromString<User>(readExample("me.200.json"))

        assertNotNull(register.tokens.accessToken)
        assertNotNull(login.user.email)
        assertNotNull(refresh.tokens.refreshToken)
        assertEquals(me.email, login.user.email)
    }

    @Test
    fun decodesMeetingExamples() {
        val created = json.decodeFromString<Meeting>(readExample("meetings.create.201.json"))
        val fetched = json.decodeFromString<Meeting>(readExample("meetings.get.200.json"))
        val joined = json.decodeFromString<Meeting>(readExample("meetings.join.200.json"))
        val list = json.decodeFromString<MeetingList>(readExample("meetings.list.200.json"))
        val joinToken = json.decodeFromString<JoinToken>(readExample("meetings.join_token.200.json"))

        assertEquals(created.id, fetched.id)
        assertNotNull(joined.joinCode)
        assertNotNull(list.items)
        assertNotNull(joinToken.token)
    }

    @Test
    fun decodesErrorExample() {
        val error = json.decodeFromString<ErrorResponse>(readExample("error.example.json"))
        assertNotNull(error.error.code)
        assertNotNull(error.error.message)
    }
}
