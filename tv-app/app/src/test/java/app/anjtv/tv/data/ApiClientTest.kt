package app.anjtv.tv.data

import kotlinx.coroutines.runBlocking
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

// REQ-016 (pairing, backend address, 401 handling), REQ-014 (now-playing model), REQ-034 (invite codes),
// REQ-036 (code requests), REQ-037 (account).
class ApiClientTest {
    private val server = MockWebServer().apply { start() }
    private var token: String? = "tv-token"
    private val api = anjtvApi(server.url("/").toString(), httpClient { token })

    @After
    fun stop() = server.shutdown()

    @Test
    fun sendsTheDeviceTokenAndParsesNowPlaying() = runBlocking {
        server.enqueue(MockResponse().setBody(NOW_PLAYING))
        val result = api.nowPlaying(2)
        assertEquals("Bearer tv-token", server.takeRequest().getHeader("Authorization"))
        assertEquals(660_000L, result.segment.offsetMs)
        assertEquals("Show 0", result.program.title)
        assertEquals(1, result.upcoming.size)
    }

    @Test
    fun pairingWithoutTokenSendsNoAuthorization() = runBlocking {
        token = null
        server.enqueue(MockResponse().setResponseCode(201).setBody(
            """{"pairing_id":"p1","pairing_code":"ABC234","status":"pending","created_at":"x","expires_at":"2026-12-06T10:10:00.000Z"}"""))
        assertEquals("ABC234", api.startPairing().pairingCode)
        assertNull(server.takeRequest().getHeader("Authorization"))
    }

    @Test
    fun inviteRedemptionPostsTheEmailAndCodeWithoutAToken() = runBlocking {
        token = null
        server.enqueue(MockResponse().setResponseCode(201).setBody("""{"device_id":"d1","device_token":"t1"}"""))
        val result = api.redeemInvite(InviteRedemptionRequest("a@example.com", "ABC234"))
        val request = server.takeRequest()
        assertEquals("/v1/invite-redemptions", request.path)
        assertEquals("""{"email":"a@example.com","invite_code":"ABC234"}""", request.body.readUtf8())
        assertNull(request.getHeader("Authorization"))
        assertEquals("t1", result.deviceToken)
    }

    @Test
    fun codeRequestPostsTheEmailWithoutAToken() = runBlocking {
        token = null
        server.enqueue(MockResponse().setResponseCode(202).setBody("""{"detail":"If that email is registered, a code is on its way"}"""))
        api.requestCode(CodeRequest("a@example.com"))
        val request = server.takeRequest()
        assertEquals("/v1/code-requests", request.path)
        assertEquals("""{"email":"a@example.com"}""", request.body.readUtf8())
        assertNull(request.getHeader("Authorization"))
    }

    @Test
    fun accountCallsCarryTheTokenAndParse() = runBlocking {
        server.enqueue(MockResponse().setBody("""{"user_id":2,"email":"a@example.com"}"""))
        server.enqueue(MockResponse().setBody(
            """{"devices":[{"device_id":"d1","device_name":"Den","created_at":"x","last_seen_at":null,"is_this_device":true}]}"""))
        server.enqueue(MockResponse().setResponseCode(204))
        assertEquals("a@example.com", api.me().email)
        assertTrue(api.myDevices().devices.single().isThisDevice)
        assertTrue(api.unpair("d1").isSuccessful)
        assertEquals("Bearer tv-token", server.takeRequest().getHeader("Authorization"))
        assertEquals("/v1/me/devices", server.takeRequest().path)
        val delete = server.takeRequest()
        assertEquals("DELETE", delete.method)
        assertEquals("/v1/me/devices/d1", delete.path)
    }

    @Test
    fun revokedTokenIsRecognised() = runBlocking {
        server.enqueue(MockResponse().setResponseCode(401).setBody("""{"title":"Unauthorized","status":401}"""))
        val error = runCatching { api.channels() }.exceptionOrNull()
        assertTrue(error!!.isUnauthorized())
    }

    @Test
    fun backendAddressesAreNormalised() {
        assertEquals("http://192.168.1.20:4242/", normalizeBackendUrl("192.168.1.20"))
        assertEquals("http://10.0.2.2:4242/", normalizeBackendUrl(" http://10.0.2.2:4242/ "))
        assertEquals("https://anjtv.tail1234.ts.net/", normalizeBackendUrl("https://anjtv.tail1234.ts.net"))
        assertEquals("http://anjtv-host:8080/", normalizeBackendUrl("anjtv-host:8080"))
        assertEquals("http://tp:4242/", normalizeBackendUrl("tp"))
        assertEquals("http://anjtv:4242/tv/", normalizeBackendUrl("anjtv/tv"))
        assertNull(normalizeBackendUrl(""))
        assertNull(normalizeBackendUrl("ftp://x"))
        assertNull(normalizeBackendUrl("two words"))
    }

    private companion object {
        val SEGMENT = """{"kind":"program","media_url":"/v1/media/abc","offset_ms":660000,"duration_ms":720000,
            "segment_start_time":"2026-12-06T20:10:00.000Z","segment_end_time":"2026-12-06T20:22:00.000Z",
            "program_title":"Show 0"}"""
        val NOW_PLAYING = """{"channel_number":2,"segment":$SEGMENT,
            "program":{"title":"Show 0","start_time":"2026-12-06T20:00:00.000Z","end_time":"2026-12-06T20:30:00.000Z"},
            "upcoming":[$SEGMENT]}"""
    }
}
