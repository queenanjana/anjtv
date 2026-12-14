package app.anjtv.tv.live

import androidx.media3.common.C
import androidx.media3.common.TrackSelectionParameters
import app.anjtv.tv.live.TrackPreferences.Choice
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

// REQ-040, REQ-041 (SPEC-006): English audio first, English subtitles only when on, and the debug
// state names the languages that play.
class TrackPreferencesTest {
    @Test
    fun englishAudioIsPreferred() {
        val params = TrackPreferences.parameters(TrackSelectionParameters.DEFAULT, subtitlesOn = false)
        assertEquals(listOf("en"), params.preferredAudioLanguages)
    }

    @Test
    fun otherSettingsAreKept() {
        // Only the language changes: codec handling and the rest of the player's choices stay (REQ-030).
        val current = TrackSelectionParameters.DEFAULT.buildUpon().setMaxAudioChannelCount(2).build()
        assertEquals(2, TrackPreferences.parameters(current, subtitlesOn = true).maxAudioChannelCount)
    }

    @Test
    fun subtitlesOffDisableTextTracks() {
        val params = TrackPreferences.parameters(TrackSelectionParameters.DEFAULT, subtitlesOn = false)
        assertTrue(C.TRACK_TYPE_TEXT in params.disabledTrackTypes)
    }

    @Test
    fun subtitlesOnPickEnglishOnly() {
        val params = TrackPreferences.parameters(TrackSelectionParameters.DEFAULT, subtitlesOn = true)
        assertFalse(C.TRACK_TYPE_TEXT in params.disabledTrackTypes)
        assertEquals(listOf("en"), params.preferredTextLanguages)
        // Untagged tracks aren't English, and a track marked default or forced in another language
        // must not show just because of its flag.
        assertFalse(params.selectUndeterminedTextLanguage)
        assertEquals(C.SELECTION_FLAG_DEFAULT or C.SELECTION_FLAG_FORCED, params.ignoredTextSelectionFlags)
    }

    @Test
    fun subtitlesCanBeTurnedOffAgain() {
        val on = TrackPreferences.parameters(TrackSelectionParameters.DEFAULT, subtitlesOn = true)
        assertTrue(C.TRACK_TYPE_TEXT in TrackPreferences.parameters(on, subtitlesOn = false).disabledTrackTypes)
    }

    @Test
    fun selectedTrackLanguageIsReported() {
        val choices = listOf(Choice("fr", selected = false), Choice("en", selected = true))
        assertEquals("en", TrackPreferences.selectedLanguage(choices))
    }

    @Test
    fun untaggedTrackIsUndetermined() {
        assertEquals("und", TrackPreferences.selectedLanguage(listOf(Choice(null, selected = true))))
    }

    @Test
    fun regionAndCaseAreDropped() {
        assertEquals("en", TrackPreferences.normalize("EN-us"))
    }

    @Test
    fun nothingSelectedIsNull() {
        assertNull(TrackPreferences.selectedLanguage(listOf(Choice("fr", selected = false))))
    }
}
