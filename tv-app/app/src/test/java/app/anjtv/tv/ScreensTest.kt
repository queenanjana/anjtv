package app.anjtv.tv

import app.anjtv.tv.ui.Screens
import org.junit.Assert.assertEquals
import org.junit.Test

// REQ-016, REQ-017, REQ-018, REQ-019, REQ-020: the adb acceptance driver finds screens by these tags.
class ScreensTest {
    @Test
    fun screenTagsMatchTheAcceptanceDriver() {
        assertEquals(
            listOf("Setup", "LiveTv", "NoSignal", "ChannelBanner", "Guide", "ProgramDetails"),
            listOf(Screens.SETUP, Screens.LIVE_TV, Screens.NO_SIGNAL, Screens.CHANNEL_BANNER, Screens.GUIDE,
                Screens.PROGRAM_DETAILS),
        )
    }
}
