package app.anjtv.tv.data

import java.time.Instant
import okhttp3.Request
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.Assert.assertEquals
import org.junit.Test

// REQ-017: segment timing follows the backend's clock, not a wrong TV clock.
class ServerClockTest {
    private val device = Instant.parse("2026-12-06T14:07:48.250Z") // 61 minutes slow
    private val clock = ServerClock { device }

    @Test
    fun usesTheBackendTimeWhenTheDeviceClockIsSkewed() {
        clock.observe("Sun, 06 Dec 2026 15:09:01 GMT")
        assertEquals(Instant.parse("2026-12-06T15:09:01.000Z"), clock.now())
    }

    @Test
    fun keepsTheDeviceClockWithinTheHeadersPrecision() {
        clock.observe("Sun, 06 Dec 2026 14:07:49 GMT")
        assertEquals(device, clock.now())
    }

    @Test
    fun ignoresAMissingOrMalformedDateHeader() {
        clock.observe(null)
        clock.observe("yesterday")
        assertEquals(device, clock.now())
    }

    @Test
    fun learnsTheBackendTimeFromResponses() {
        val server = MockWebServer().apply { start() }
        server.enqueue(MockResponse().setHeader("Date", "Sun, 06 Dec 2026 15:09:01 GMT").setBody("{}"))
        httpClient(clock) { null }.newCall(Request.Builder().url(server.url("/")).build()).execute().close()
        server.shutdown()
        assertEquals(Instant.parse("2026-12-06T15:09:01.000Z"), clock.now())
    }
}
