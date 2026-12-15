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
 * whole. Keys are segment start times; a refresh compares the queue with the schedule by key and
 * replaces what changed, so moved breaks are picked up before they play.
 */
object LivePlaylist {
    fun clips(nowPlaying: NowPlaying, backendUrl: String, now: Instant): List<Clip> {
        val current = nowPlaying.segment
        val remaining = (Instant.parse(current.endTime).toEpochMilli() - now.toEpochMilli()).coerceAtLeast(1_000)
        val first = clip(current, backendUrl, current.offsetMs, current.offsetMs + remaining)
        return listOf(first) + nowPlaying.upcoming.map { clip(it, backendUrl, it.offsetMs, it.offsetMs + it.durationMs) }
    }

    /**
     * How a refresh changes the queue (REQ-017). `queued` starts with the clip playing now; `fresh`
     * is [clips] of a new now-playing. Queued clips the schedule no longer matches, and every clip
     * after them, are replaced; a changed playing segment retunes at the live position.
     */
    fun refresh(queued: List<Clip>, fresh: List<Clip>): QueueChange {
        val playing = queued.firstOrNull() ?: return QueueChange.Retune(fresh)
        val current = fresh.firstOrNull() ?: return QueueChange.None
        val live = fresh.firstOrNull { it.key == playing.key }
        if (live != null && !samePlan(playing.segment, live.segment, live === current)) return QueueChange.Retune(fresh)
        if (live == null && playing.key > current.key) return QueueChange.Retune(fresh)
        val ahead = fresh.filter { it.key > playing.key }
        val rest = queued.drop(1)
        for (i in ahead.indices) {
            val q = rest.getOrNull(i) ?: return QueueChange.Replace(queued.size, ahead.drop(i))
            val f = ahead[i]
            if (q.key != f.key || !samePlan(q.segment, f.segment, f === current)) return QueueChange.Replace(1 + i, ahead.drop(i))
        }
        return QueueChange.None
    }

    /**
     * The same piece of the schedule: start, end, file and length. The offset is compared too, except
     * for the segment airing now, whose offset is the live position rather than where it starts.
     */
    private fun samePlan(a: Segment, b: Segment, bIsLive: Boolean) =
        a.startTime == b.startTime && a.endTime == b.endTime && a.mediaUrl == b.mediaUrl &&
            a.durationMs == b.durationMs && (bIsLive || a.offsetMs == b.offsetMs)

    private fun clip(segment: Segment, backendUrl: String, startMs: Long, endMs: Long) =
        Clip(segment.startTime, backendUrl.trimEnd('/') + segment.mediaUrl, startMs, endMs, segment,
            SideSubtitle.of(segment, backendUrl))
}

/** What a refresh does to the queue (REQ-017). */
sealed interface QueueChange {
    /** The queue matches the schedule. */
    data object None : QueueChange

    /** Start again from the live position with these clips. */
    data class Retune(val clips: List<Clip>) : QueueChange

    /** Drop queued clips from index [from] (0 is the one playing) and queue [clips] instead. */
    data class Replace(val from: Int, val clips: List<Clip>) : QueueChange
}
