package app.anjtv.tv.guide

import app.anjtv.tv.data.GuideProgram
import java.time.Instant
import org.junit.Assert.assertEquals
import org.junit.Test

// REQ-019: a Guide box shows the show's name; the episode title stays in the details.
class GuideCellLabelTest {
    private val start = Instant.parse("2026-12-14T18:00:00Z")
    private val end = Instant.parse("2026-12-14T18:30:00Z")

    private fun cell(title: String, show: String?) = GuideCell(start, end,
        GuideProgram(title = title, showTitle = show, startTime = start.toString(), endTime = end.toString()))

    @Test
    fun showsTheShowNameNotTheEpisodeTitle() {
        assertEquals("Full House", cell("Room for One More?", "Full House").label)
    }

    @Test
    fun fallsBackToTheTitleWithoutAShow() {
        assertEquals("Mother Load", cell("Mother Load", null).label)
        assertEquals("Mother Load", cell("Mother Load", " ").label)
    }

    @Test
    fun emptySlotHasNoLabel() {
        assertEquals("", GuideCell(start, end, null).label)
    }
}
