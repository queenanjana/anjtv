package app.anjtv.tv.live

import androidx.media3.common.MimeTypes
import app.anjtv.tv.data.NowPlaying
import app.anjtv.tv.data.Program
import app.anjtv.tv.data.Segment
import app.anjtv.tv.data.SubtitleRef
import app.anjtv.tv.data.anjtvApi
import app.anjtv.tv.data.httpClient
import java.time.Instant
import kotlinx.coroutines.runBlocking
import okhttp3.Request
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

// REQ-041 (SPEC-006): Plex subtitles go with each clip, and one that fails to load never stops playback.
class LivePlayerSubtitleItemTest {
    private val server = MockWebServer().apply { start() }

    @After
    fun stop() = server.shutdown()

    private fun segment(vararg subtitles: SubtitleRef) = Segment("program", "/v1/media/ep", 0, 60_000,
        "2026-12-14T20:00:00.000Z", "2026-12-14T20:01:00.000Z", "Show", subtitles.toList())

    @Test
    fun englishPlexSubtitlesBecomeSideLoadedTracks() {
        val sides = SideSubtitle.of(segment(
            SubtitleRef("en", "srt", "/v1/subtitles/1"),
            SubtitleRef("en", "vtt", "/v1/subtitles/2"),
            SubtitleRef("en", "ass", "/v1/subtitles/3"),
        ), "http://10.0.2.2:4242/")
        assertEquals(listOf(
            SideSubtitle("http://10.0.2.2:4242/v1/subtitles/1", MimeTypes.APPLICATION_SUBRIP, "en"),
            SideSubtitle("http://10.0.2.2:4242/v1/subtitles/2", MimeTypes.TEXT_VTT, "en"),
            SideSubtitle("http://10.0.2.2:4242/v1/subtitles/3", MimeTypes.TEXT_SSA, "en"),
        ), sides)
    }

    @Test
    fun otherLanguagesAndUnknownFormatsAreLeftOut() {
        val sides = SideSubtitle.of(segment(
            SubtitleRef("fr", "srt", "/v1/subtitles/4"),
            SubtitleRef("en", "pgs", "/v1/subtitles/5"),
        ), "http://x:4242/")
        assertTrue(sides.isEmpty())
    }

    @Test
    fun eachClipCarriesItsSegmentsSubtitles() {
        val withSubs = segment(SubtitleRef("en", "srt", "/v1/subtitles/1"))
        val nowPlaying = NowPlaying(2, withSubs, Program("Show", withSubs.startTime, withSubs.endTime),
            listOf(segment().copy(startTime = "2026-12-14T20:01:00.000Z", endTime = "2026-12-14T20:02:00.000Z")))
        val clips = LivePlaylist.clips(nowPlaying, "http://x:4242", Instant.parse("2026-12-14T20:00:10.000Z"))
        assertEquals(listOf("http://x:4242/v1/subtitles/1"), clips[0].subtitles.map { it.url })
        assertTrue(clips[1].subtitles.isEmpty()) // a commercial or show without subtitles
    }

    @Test
    fun nowPlayingWithoutSubtitlesStillParses() = runBlocking {
        // An older backend sends no `subtitles` field (phase 1 servers).
        server.enqueue(MockResponse().setBody("""{"channel_number":2,"segment":{"kind":"program",
            "media_url":"/v1/media/ep","offset_ms":0,"duration_ms":1000,
            "segment_start_time":"2026-12-14T20:00:00.000Z","segment_end_time":"2026-12-14T20:00:01.000Z",
            "program_title":"Show"},"program":{"title":"Show","start_time":"2026-12-14T20:00:00.000Z",
            "end_time":"2026-12-14T20:30:00.000Z"},"upcoming":[]}"""))
        val result = anjtvApi(server.url("/").toString(), httpClient { "t" }).nowPlaying(2)
        assertTrue(result.segment.subtitles.isEmpty())
    }

    @Test
    fun failedSubtitleLoadsComeBackEmpty() {
        server.enqueue(MockResponse().setResponseCode(502).setBody("""{"title":"Plex unavailable"}"""))
        val response = httpClient { "t" }.newCall(Request.Builder().url(server.url("/v1/subtitles/1")).build()).execute()
        assertEquals(200, response.code)
        assertEquals("", response.body?.string())
    }

    @Test
    fun unreachableSubtitleServerComesBackEmpty() {
        val url = server.url("/v1/subtitles/1")
        server.shutdown()
        val response = httpClient { "t" }.newCall(Request.Builder().url(url).build()).execute()
        assertEquals(200, response.code)
    }

    @Test
    fun otherFailuresAreNotHidden() {
        server.enqueue(MockResponse().setResponseCode(502))
        val response = httpClient { "t" }.newCall(Request.Builder().url(server.url("/v1/media/ep")).build()).execute()
        assertEquals(502, response.code) // a failing channel still goes to No Signal (REQ-020)
    }
}
