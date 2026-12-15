package app.anjtv.tv.live

import app.anjtv.tv.data.NowPlaying
import app.anjtv.tv.data.Program
import app.anjtv.tv.data.Segment
import java.time.Instant
import org.junit.Assert.assertEquals
import org.junit.Test

// REQ-017: start at the live position, then play the following segments back to back.
class LivePlaylistTest {
    private fun segment(start: String, end: String, offset: Long, duration: Long, url: String) =
        Segment("program", url, offset, duration, start, end, "Show")

    private val nowPlaying = NowPlaying(
        channelNumber = 2,
        segment = segment("2026-12-06T20:10:00.000Z", "2026-12-06T20:22:00.000Z", 660_000, 720_000, "/v1/media/ep"),
        program = Program("Show", "2026-12-06T20:00:00.000Z", "2026-12-06T20:30:00.000Z"),
        upcoming = listOf(
            segment("2026-12-06T20:22:00.000Z", "2026-12-06T20:26:00.000Z", 0, 240_000, "/v1/media/ad"),
            segment("2026-12-06T20:26:00.000Z", "2026-12-06T20:30:00.000Z", 0, 240_000, "/v1/media/bump"),
        ),
    )

    @Test
    fun currentClipRunsFromLivePositionToSegmentEnd() {
        val clips = LivePlaylist.clips(nowPlaying, "http://10.0.2.2:4242/", Instant.parse("2026-12-06T20:11:00.000Z"))
        val first = clips.first()
        assertEquals("http://10.0.2.2:4242/v1/media/ep", first.url)
        assertEquals(660_000L, first.startMs)
        assertEquals(660_000L + 660_000L, first.endMs) // 11 minutes left in the segment
        assertEquals(listOf(0L to 240_000L, 0L to 240_000L), clips.drop(1).map { it.startMs to it.endMs })
    }

    @Test
    fun currentClipEndsOnTheBackendClockWhenTheDeviceClockIsSlow() {
        val clock = app.anjtv.tv.data.ServerClock { Instant.parse("2026-12-06T19:10:00.000Z") } // an hour slow
        clock.observe("Sun, 06 Dec 2026 20:11:00 GMT")
        val first = LivePlaylist.clips(nowPlaying, "http://x:4242/", clock.now()).first()
        assertEquals(660_000L + 660_000L, first.endMs) // not 71 minutes on
    }

    private val at = Instant.parse("2026-12-06T20:11:00.000Z")

    private fun clipsOf(np: NowPlaying, now: Instant = at) = LivePlaylist.clips(np, "http://x:4242/", now)

    @Test
    fun refreshKeepsAQueueThatMatchesTheSchedule() {
        val queued = clipsOf(nowPlaying)
        assertEquals(QueueChange.None, LivePlaylist.refresh(queued, clipsOf(nowPlaying, Instant.parse("2026-12-06T20:12:00.000Z"))))
    }

    @Test
    fun refreshAppendsSegmentsNotQueued() {
        val clips = clipsOf(nowPlaying)
        val change = LivePlaylist.refresh(clips.take(2), clips)
        assertEquals(QueueChange.Replace(2, clips.drop(2)), change)
        assertEquals(QueueChange.Retune(clips), LivePlaylist.refresh(emptyList(), clips))
    }

    // REQ-017, REQ-031: breaks moved after the segments were queued play where they now are.
    @Test
    fun refreshReplacesAQueuedSegmentWhoseBreakMoved() {
        val queued = clipsOf(nowPlaying)
        val moved = nowPlaying.copy(upcoming = listOf(
            segment("2026-12-06T20:22:00.000Z", "2026-12-06T20:25:00.000Z", 0, 180_000, "/v1/media/ad"),
            segment("2026-12-06T20:25:00.000Z", "2026-12-06T20:30:00.000Z", 0, 300_000, "/v1/media/bump"),
        ))
        val fresh = clipsOf(moved)
        assertEquals(QueueChange.Replace(1, fresh.drop(1)), LivePlaylist.refresh(queued, fresh))
    }

    @Test
    fun refreshReplacesAQueuedSegmentThatNowStartsElsewhereInTheFile() {
        val queued = clipsOf(nowPlaying)
        val moved = nowPlaying.copy(upcoming = listOf(nowPlaying.upcoming[0].copy(offsetMs = 60_000), nowPlaying.upcoming[1]))
        val fresh = clipsOf(moved)
        assertEquals(QueueChange.Replace(1, fresh.drop(1)), LivePlaylist.refresh(queued, fresh))
    }

    @Test
    fun refreshRetunesWhenThePlayingSegmentChanged() {
        val queued = clipsOf(nowPlaying)
        val moved = nowPlaying.copy(segment = segment("2026-12-06T20:10:00.000Z", "2026-12-06T20:24:00.000Z", 720_000, 840_000, "/v1/media/ep"))
        val fresh = clipsOf(moved, Instant.parse("2026-12-06T20:12:00.000Z"))
        assertEquals(QueueChange.Retune(fresh), LivePlaylist.refresh(queued, fresh))
    }

    @Test
    fun refreshAtASegmentBoundaryKeepsTheNextQueuedClip() {
        val queued = clipsOf(nowPlaying)
        // The schedule has moved on to the ad while the player still finishes the episode clip.
        val next = NowPlaying(2, nowPlaying.upcoming[0].copy(offsetMs = 500), nowPlaying.program, nowPlaying.upcoming.drop(1))
        val fresh = clipsOf(next, Instant.parse("2026-12-06T20:22:00.500Z"))
        assertEquals(QueueChange.None, LivePlaylist.refresh(queued, fresh))
    }
}
