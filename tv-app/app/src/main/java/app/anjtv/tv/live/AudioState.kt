package app.anjtv.tv.live

import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.Tracks
import androidx.media3.common.util.UnstableApi

/**
 * The audio of the playing segment, for the debug state (REQ-030): its MIME type, or `none`, and
 * whether any renderer can decode it. Unsupported audio leaves the video playing silently, so the
 * app records it instead of failing without a trace.
 */
data class AudioState(val format: String, val supported: Boolean) {
    /** One audio track of a segment, reduced to what the state needs. */
    data class Candidate(val mimeType: String?, val supported: Boolean, val selected: Boolean)

    companion object {
        const val NONE = "none"

        /** The selected audio track if there is one, else the first; a file with none is fine. */
        fun of(candidates: List<Candidate>): AudioState {
            val track = candidates.firstOrNull { it.selected } ?: candidates.firstOrNull()
                ?: return AudioState(NONE, true)
            return AudioState(track.mimeType ?: NONE, track.supported)
        }

        @OptIn(UnstableApi::class)
        fun candidates(tracks: Tracks): List<Candidate> = tracks.groups
            .filter { it.type == C.TRACK_TYPE_AUDIO }
            .flatMap { group ->
                (0 until group.length).map { i ->
                    Candidate(
                        mimeType = group.getTrackFormat(i).sampleMimeType,
                        supported = group.isTrackSupported(i),
                        selected = group.isTrackSelected(i),
                    )
                }
            }
    }
}
