package app.anjtv.tv.ui

import app.anjtv.tv.data.GuideProgram
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

// REQ-019: a future program's details line in the Guide.
class ProgramDetailsTest {
    private fun program(show: String? = null, season: Int? = null, episode: Int? = null, year: Int? = null) =
        GuideProgram("Pilot", show, season, episode, year, null, "2026-12-06T20:00:00.000Z", "2026-12-06T20:30:00.000Z")

    @Test
    fun showEpisodeAndYear() {
        assertEquals("Frasier · S1 E2 · 1993", detailsLine(program("Frasier", 1, 2, 1993)))
    }

    @Test
    fun leavesOutWhatIsNotKnown() {
        assertEquals("E4", detailsLine(program(episode = 4)))
        assertNull(detailsLine(program()))
        assertEquals("1990", detailsLine(program(show = "Pilot", year = 1990))) // show same as title
    }
}
