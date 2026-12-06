package app.anjtv.tv.live

import app.anjtv.tv.data.Channel
import app.anjtv.tv.data.Program
import java.time.ZoneId
import java.util.Locale
import org.junit.Assert.assertEquals
import org.junit.Test

// REQ-018: the banner shows number, name, program title and start–end times.
class BannerTextTest {
    private val channel = Channel(3, "Star Trek", true)
    private val program = Program("The Trouble with Tribbles", "2026-12-07T01:00:00.000Z", "2026-12-07T02:00:00.000Z")

    @Test
    fun showsChannelTitleAndLocalTimes() {
        val text = BannerText.of(channel, program, ZoneId.of("America/Toronto"), Locale.CANADA)
        assertEquals("3  Star Trek", text.channel)
        assertEquals("The Trouble with Tribbles", text.title)
        assertEquals(true, text.times.startsWith("8:00"))
        assertEquals(true, text.times.contains("9:00"))
    }

    @Test
    fun noProgramYetLeavesTitleAndTimesEmpty() {
        val text = BannerText.of(channel, null, ZoneId.of("UTC"), Locale.CANADA)
        assertEquals("", text.title)
        assertEquals("", text.times)
    }
}
