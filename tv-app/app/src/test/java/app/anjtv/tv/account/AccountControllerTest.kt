package app.anjtv.tv.account

import okhttp3.MediaType.Companion.toMediaType
import okhttp3.ResponseBody.Companion.toResponseBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test
import retrofit2.HttpException
import retrofit2.Response
import java.io.IOException

// REQ-037 ("My anjtv"), REQ-036 (the per-email limit on codes for another TV).
class AccountControllerTest {
    @Test
    fun itemNamesAreWhatTheDriverChooses() {
        assertEquals("SendCode", AccountController.SEND_CODE)
        assertEquals("Unpair:d1", AccountController.UNPAIR + "d1")
    }

    @Test
    fun tooManyCodesSaysHowLongToWait() {
        assertEquals("Too many codes. Try again in 60 minutes.",
            AccountController.tooManyMessage(httpError(429, "Retry-After" to "3600")))
        assertEquals("Too many codes. Try again in 1 minute.",
            AccountController.tooManyMessage(httpError(429, "Retry-After" to "5")))
        assertEquals("Too many codes. Try again later.", AccountController.tooManyMessage(httpError(429)))
    }

    @Test
    fun otherFailuresAreNotRateLimits() {
        assertNull(AccountController.tooManyMessage(httpError(502)))
        assertNull(AccountController.tooManyMessage(IOException("down")))
    }

    private fun httpError(code: Int, vararg headers: Pair<String, String>): HttpException {
        val body = """{"title":"x","status":$code}""".toResponseBody("application/problem+json".toMediaType())
        val raw = okhttp3.Response.Builder()
            .code(code).message("x").protocol(okhttp3.Protocol.HTTP_1_1)
            .request(okhttp3.Request.Builder().url("http://tv/v1/me/code-requests").build())
            .apply { headers.forEach { (name, value) -> header(name, value) } }
            .body(body)
            .build()
        return HttpException(Response.error<Any>(body, raw))
    }
}
