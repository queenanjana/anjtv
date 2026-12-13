package app.anjtv.tv.ui

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import retrofit2.HttpException
import retrofit2.Response
import java.io.IOException

// REQ-016 (Setup: default server address, email and code, new codes), REQ-034 (code typing), REQ-036.
class SetupInputTest {
    @Test
    fun setupFillsInTheBuildDefaultUntilAnAddressWasUsed() {
        assertEquals("http://192.168.4.71:4242", initialBackendAddress(null, "http://192.168.4.71:4242"))
        assertEquals("http://10.0.2.2:4242/", initialBackendAddress("http://10.0.2.2:4242/", "http://192.168.4.71:4242"))
    }

    @Test
    fun inviteCodesIgnoreCaseSpacesAndDashes() {
        assertEquals("ABC234", normalizeInviteCode(" abc-234 "))
        assertEquals("ABC234", normalizeInviteCode("a b c 2 3 4"))
    }

    @Test
    fun refusedEmailAndCodeGetTheOneNeutralMessage() {
        val message = inviteRefusalMessage(httpError(400), "http://tv/")
        assertEquals("That email and code don't match an invitation. Check them, or send yourself a new code.", message)
    }

    @Test
    fun emailsAreTrimmedAndCheckedLoosely() {
        assertEquals("friend@example.com", normalizeEmail(" friend@example.com "))
        assertNull(normalizeEmail("friend"))
        assertNull(normalizeEmail("a@b"))
        assertNull(normalizeEmail("two@@example.com"))
        assertNull(normalizeEmail("sp ace@example.com"))
    }

    @Test
    fun newCodeRequestsSayTheSameOrHowLongToWait() {
        assertEquals("If that email is registered, a code is on its way", codeRequestMessage(null, "http://tv/"))
        assertEquals("Too many requests. Wait 60 minutes, then try again.",
            codeRequestMessage(httpError(429, "Retry-After" to "3600"), "http://tv/"))
        assertTrue(codeRequestMessage(IOException("x"), "http://tv/").startsWith("Can't reach"))
    }

    @Test
    fun lockoutSaysHowLongToWait() {
        assertEquals("Too many tries. Wait 15 minutes, then try again.",
            inviteRefusalMessage(httpError(429, "Retry-After" to "900"), "http://tv/"))
        assertEquals("Too many tries. Wait 1 minute, then try again.",
            inviteRefusalMessage(httpError(429, "Retry-After" to "20"), "http://tv/"))
    }

    @Test
    fun unreachableServerIsNamed() {
        assertEquals("Can't reach http://tv/. Check the address and try again.",
            inviteRefusalMessage(IOException("refused"), "http://tv/"))
    }

    private fun httpError(code: Int, vararg headers: Pair<String, String>): HttpException {
        val body = """{"title":"x","status":$code}""".toResponseBody("application/problem+json".toMediaType())
        val raw = okhttp3.Response.Builder()
            .code(code).message("x").protocol(okhttp3.Protocol.HTTP_1_1)
            .request(okhttp3.Request.Builder().url("http://tv/v1/invite-redemptions").build())
            .apply { headers.forEach { (name, value) -> header(name, value) } }
            .body(body)
            .build()
        return HttpException(Response.error<Any>(body, raw))
    }
}
