package app.anjtv.tv.live

import app.anjtv.tv.data.NowPlaying
import app.anjtv.tv.data.Segment
import java.time.Instant

/** One segment as a clip of its file: play [startMs, endMs) of `url`, with its Plex subtitles (REQ-041). */
data class Clip(
    val key: String,
    val url: String,
    val startMs: Long,
    val endMs: Long,
    val segment: Segment,
    val subtitles: List<SideSubtitle> = emptyList(),
)

/**
 * Turns now-playing into clips the player queues back to back (REQ-017). The current segment
 * starts at the live position and runs to the segment's end on the clock; later segments are
 * whole. Keys are segment start times, so a refresh only appends segments not queued yet.
 */
object LivePlaylist {
    fun clips(nowPlaying: NowPlaying, backendUrl: String, now: Instant): List<Clip> {
        val current = nowPlaying.segment
        val remaining = (Instant.parse(current.endTime).toEpochMilli() - now.toEpochMilli()).coerceAtLeast(1_000)
        val first = clip(current, backendUrl, current.offsetMs, current.offsetMs + remaining)
        return listOf(first) + nowPlaying.upcoming.map { clip(it, backendUrl, it.offsetMs, it.offsetMs + it.durationMs) }
    }

    /** Clips not queued yet: those starting after the last queued one. */
    fun newClips(queuedKeys: List<String>, fresh: List<Clip>): List<Clip> {
        val last = queuedKeys.lastOrNull() ?: return fresh
        return fresh.filter { it.key > last }
    }

    private fun clip(segment: Segment, backendUrl: String, startMs: Long, endMs: Long) =
        Clip(segment.startTime, backendUrl.trimEnd('/') + segment.mediaUrl, startMs, endMs, segment,
            SideSubtitle.of(segment, backendUrl))
}
