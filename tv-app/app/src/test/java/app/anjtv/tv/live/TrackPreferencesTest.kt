package app.anjtv.tv.live

import androidx.media3.common.TrackSelectionParameters
import app.anjtv.tv.live.TrackPreferences.Choice
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

// REQ-040 (SPEC-006): English audio first, and the debug state names the language that plays.
class TrackPreferencesTest {
    @Test
    fun englishAudioIsPreferred() {
        val params = TrackPreferences.parameters(TrackSelectionParameters.DEFAULT)
        assertEquals(listOf("en"), params.preferredAudioLanguages)
    }

    @Test
    fun otherSettingsAreKept() {
        // Only the language changes: codec handling and the rest of the player's choices stay (REQ-030).
        val current = TrackSelectionParameters.DEFAULT.buildUpon().setMaxAudioChannelCount(2).build()
        assertEquals(2, TrackPreferences.parameters(current).maxAudioChannelCount)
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
