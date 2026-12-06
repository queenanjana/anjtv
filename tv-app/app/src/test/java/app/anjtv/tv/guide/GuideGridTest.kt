package app.anjtv.tv.guide

import app.anjtv.tv.data.GuideChannel
import app.anjtv.tv.data.GuideProgram
import java.time.Duration
import java.time.Instant
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

// REQ-019: the Guide grid's layout, focus and scrolling, without a TV.
class GuideGridTest {
    private val origin = Instant.parse("2026-12-06T20:00:00Z")
    private val now = origin.plus(Duration.ofMinutes(10))

    private fun at(minutes: Long) = origin.plus(Duration.ofMinutes(minutes))

    private fun program(title: String, from: Long, to: Long) =
        GuideProgram(title = title, startTime = at(from).toString(), endTime = at(to).toString())

    private fun episodes(prefix: String) = (0 until 48).map { program("$prefix $it", 30L * it, 30L * it + 30) }

    private val channels = listOf(
        GuideChannel(2, "Sitcom Gold", true, episodes("Ep")),
        GuideChannel(3, "Star Trek", true, listOf(program("Long", -60, 100), program("After", 100, 130))),
        GuideChannel(4, "Christmas Movies", false, emptyList()),
    )

    @Test
    fun opensOnTheChannelAndProgramAiringNow() {
        val grid = GuideGrid.openAt(now, channels, 3)
        assertEquals(origin, grid.origin)
        assertEquals(1, grid.focusRow)
        assertEquals("Long", grid.focused()?.program?.title)
        assertEquals(6, grid.columns.size)
        assertEquals(Duration.ofHours(3), Duration.between(grid.windowStart, grid.windowEnd))
    }

    @Test
    fun floorsToTheHalfHour() {
        assertEquals(origin, GuideGrid.floorToColumn(Instant.parse("2026-12-06T20:29:59.900Z")))
        assertEquals(at(30), GuideGrid.floorToColumn(at(30)))
    }

    @Test
    fun programsAreClippedToTheGuideAndGapsSplitIntoColumns() {
        val grid = GuideGrid.openAt(now, channels, 2)
        val trek = grid.cells(1)
        assertEquals(at(0), trek.first().start) // started an hour before the guide
        assertEquals(at(100), trek[1].start)
        assertNull(trek[2].program)
        assertEquals(at(150), trek[2].end) // empty time ends at the next column boundary
        val empty = grid.cells(2)
        assertEquals(48, empty.size)
        assertEquals(grid.limit, empty.last().end)
    }

    @Test
    fun movingRightScrollsByColumnsAndStopsAt24Hours() {
        var grid = GuideGrid.openAt(now, channels, 2)
        repeat(7) { grid = grid.moveTime(+1) }
        assertEquals(at(210), grid.focusTime)
        assertEquals(at(60), grid.windowStart)
        repeat(100) { grid = grid.moveTime(+1) }
        assertEquals(grid.limit, grid.windowEnd)
        assertTrue(grid.hoursAheadOf(now) in 21.0..24.0)
        repeat(100) { grid = grid.moveTime(-1) }
        assertEquals(origin, grid.windowStart)
    }

    @Test
    fun upAndDownKeepTheTimeAndClampToTheLineUp() {
        var grid = GuideGrid.openAt(now, channels, 2).moveTime(+1)
        grid = grid.moveRow(+1)
        assertEquals("Long", grid.focused()?.program?.title)
        grid = grid.moveRow(+5)
        assertEquals(2, grid.focusRow)
        assertNull(grid.focused()?.program)
        assertEquals(0, grid.moveRow(-9).focusRow)
    }

    @Test
    fun visibleCellsAreClippedToTheWindow() {
        val grid = GuideGrid.openAt(now, channels, 3)
        val cells = grid.visibleCells(1)
        assertEquals(grid.windowStart, cells.first().start)
        assertEquals(grid.windowEnd, cells.last().end)
    }

    @Test
    fun focusIsNowNextLaterOrPast() {
        var grid = GuideGrid.openAt(now, channels, 2)
        assertEquals("now", grid.focusWhen(now))
        grid = grid.moveTime(+1)
        assertEquals("next", grid.focusWhen(now))
        assertEquals("later", grid.moveTime(+1).focusWhen(now))
        assertEquals("past", GuideGrid.openAt(now, channels, 2).focusWhen(at(45)))
    }

    @Test
    fun aRowOffAllDayStillScrollsBothWays() {
        val offAir = listOf(GuideChannel(4, "Christmas Movies", false, listOf(program("Offair", -60, 24 * 60 + 60))))
        var grid = GuideGrid.openAt(now, offAir, 4)
        repeat(60) { grid = grid.moveTime(+1) }
        assertEquals(grid.limit, grid.windowEnd)
        assertEquals("Offair", grid.focused()?.program?.title)
        repeat(60) { grid = grid.moveTime(-1) }
        assertEquals(origin, grid.windowStart)
    }

    @Test
    fun aMovieRunningPastTheWindowScrollsBeforeTheNextProgram() {
        val movie = listOf(GuideChannel(4, "Movies", true,
            listOf(program("Movie", 0, 240), program("Next", 240, 330))))
        var grid = GuideGrid.openAt(now, movie, 4).moveTime(+1)
        assertEquals(at(30), grid.windowStart)
        assertEquals("Movie", grid.focused()?.program?.title)
        repeat(2) { grid = grid.moveTime(+1) }
        assertEquals("Next", grid.focused()?.program?.title)
        assertEquals(at(90), grid.windowStart)
    }
}
