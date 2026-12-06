package app.anjtv.tv.live

import app.anjtv.tv.data.Channel
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

// REQ-018: CH+/CH- and D-pad step through the line-up; digits tune after a pause.
class ChannelKeysTest {
    private val lineup = listOf(2, 3, 4, 5, 6).map { Channel(it, "Ch $it", true) }

    @Test
    fun upAndDownStepAndWrap() {
        assertEquals(3, ChannelKeys.step(lineup, 2, +1))
        assertEquals(2, ChannelKeys.step(lineup, 3, -1))
        assertEquals(2, ChannelKeys.step(lineup, 6, +1))
        assertEquals(6, ChannelKeys.step(lineup, 2, -1))
        assertEquals(2, ChannelKeys.step(lineup, 99, +1))
        assertNull(ChannelKeys.step(emptyList(), 2, +1))
    }

    @Test
    fun digitsCollectUntilFinished() {
        val entry = DigitEntry()
        entry.add(1)
        assertEquals("12", entry.add(2))
        assertEquals(12, entry.finish())
        assertEquals("", entry.typed)
        assertNull(entry.finish())
    }

    @Test
    fun aFourthDigitStartsOver() {
        val entry = DigitEntry()
        listOf(1, 2, 3).forEach { entry.add(it) }
        assertEquals("4", entry.add(4))
    }
}
