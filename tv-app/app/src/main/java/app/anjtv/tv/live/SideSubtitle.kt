package app.anjtv.tv.live

import androidx.media3.common.MimeTypes
import app.anjtv.tv.data.Segment

/**
 * A Plex subtitle the player loads beside a clip's file (REQ-041): absolute URL, MIME type and
 * language. English only; formats the player can't read are left out. A file's own English track
 * still wins: Media3 lists the file's tracks first and keeps the first of equally good ones.
 */
data class SideSubtitle(val url: String, val mimeType: String, val language: String) {
    companion object {
        private val MIME_TYPES = mapOf(
            "srt" to MimeTypes.APPLICATION_SUBRIP,
            "vtt" to MimeTypes.TEXT_VTT,
            "ass" to MimeTypes.TEXT_SSA,
        )

        fun of(segment: Segment, backendUrl: String): List<SideSubtitle> = segment.subtitles
            .filter { TrackPreferences.normalize(it.language) == TrackPreferences.ENGLISH }
            .mapNotNull { ref ->
                MIME_TYPES[ref.format]?.let { SideSubtitle(backendUrl.trimEnd('/') + ref.url, it, TrackPreferences.ENGLISH) }
            }
    }
}
