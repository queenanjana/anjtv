package app.anjtv.tv.live

import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.TrackSelectionParameters
import androidx.media3.common.Tracks
import androidx.media3.common.util.UnstableApi

/**
 * Which audio track plays (REQ-040): English first, even when the file marks another track as
 * default. Media3 ranks a preferred-language match above the default flag, then picks the
 * default-flagged one among several English tracks, and never a track the box can't decode (REQ-030).
 * A file with no English track keeps its default (or first) track.
 *
 * Subtitles (REQ-041): on shows an English track and nothing else. The file's default and forced
 * flags are ignored, so a French track marked default is never picked, and untagged tracks don't
 * count as English. Off disables text tracks altogether.
 */
object TrackPreferences {
    const val ENGLISH = "en"
    const val UNDETERMINED = "und"
    const val NONE = "none"

    /** One track of a segment, reduced to its language and whether it plays. */
    data class Choice(val language: String?, val selected: Boolean)

    fun parameters(current: TrackSelectionParameters, subtitlesOn: Boolean): TrackSelectionParameters =
        current.buildUpon()
            .setPreferredAudioLanguage(ENGLISH)
            .setPreferredTextLanguage(ENGLISH)
            .setSelectUndeterminedTextLanguage(false)
            .setIgnoredTextSelectionFlags(C.SELECTION_FLAG_DEFAULT or C.SELECTION_FLAG_FORCED)
            .setTrackTypeDisabled(C.TRACK_TYPE_TEXT, !subtitlesOn)
            .build()

    /** The selected track's language (`en`, `fr`, ...), `und` when it has none, null when none plays. */
    fun selectedLanguage(choices: List<Choice>): String? =
        choices.firstOrNull { it.selected }?.let { normalize(it.language) }

    /** Media3 already maps ISO 639-2 codes to 639-1 (`eng` → `en`); drop region and case. */
    fun normalize(language: String?): String =
        language?.substringBefore('-')?.lowercase()?.takeIf { it.isNotBlank() } ?: UNDETERMINED

    @OptIn(UnstableApi::class)
    fun choices(tracks: Tracks, type: Int): List<Choice> = tracks.groups
        .filter { it.type == type }
        .flatMap { group ->
            (0 until group.length).map { i -> Choice(group.getTrackFormat(i).language, group.isTrackSelected(i)) }
        }
}
