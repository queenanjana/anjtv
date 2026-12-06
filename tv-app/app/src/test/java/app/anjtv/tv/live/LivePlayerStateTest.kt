package app.anjtv.tv.live

import androidx.media3.common.Player
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

// REQ-017: the handoff between queued clips still counts as playing; REQ-020: a stopped player does not.
class LivePlayerStateTest {
    @Test
    fun rebufferingWithPlayOnIsPlaying() {
        assertTrue(LivePlayer.isPlaying(true, Player.STATE_READY))
        assertTrue(LivePlayer.isPlaying(true, Player.STATE_BUFFERING))
    }

    @Test
    fun stoppedEndedOrPausedIsNotPlaying() {
        assertFalse(LivePlayer.isPlaying(true, Player.STATE_IDLE))
        assertFalse(LivePlayer.isPlaying(true, Player.STATE_ENDED))
        assertFalse(LivePlayer.isPlaying(false, Player.STATE_READY))
    }
}
