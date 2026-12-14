package app.anjtv.tv.guide

import app.anjtv.tv.data.GuideChannel
import app.anjtv.tv.data.GuideProgram
import java.time.Duration
import java.time.Instant
import java.time.ZoneOffset
import java.time.temporal.ChronoUnit

/** One box in a Guide row: a program, or an empty slot where the channel has nothing listed. */
data class GuideCell(val start: Instant, val end: Instant, val program: GuideProgram?) {
    operator fun contains(time: Instant) = !time.isBefore(start) && time.isBefore(end)

    /** What the box shows (REQ-019): the show's name, or the program title when it has no show. */
    val label: String get() = program?.showTitle?.takeIf { it.isNotBlank() } ?: program?.title ?: ""
}

/**
 * The cable-box Guide (REQ-019): channels as rows, 30-minute columns, [VISIBLE] on screen,
 * up to [AHEAD] from the half hour before now. Pure state, so it is tested without a TV.
 *
 * The focus is a row and a time inside the focused cell; moving left or right jumps to the
 * neighbouring cell, and the visible window scrolls by whole columns to keep the focus on screen.
 */
data class GuideGrid(
    val origin: Instant,
    val channels: List<GuideChannel>,
    val focusRow: Int = 0,
    val focusTime: Instant = origin,
    val windowStart: Instant = origin,
    val topRow: Int = 0,
) {
    val windowEnd: Instant get() = windowStart.plus(VISIBLE)
    val limit: Instant get() = origin.plus(AHEAD)

    /** Start times of the visible 30-minute columns. */
    val columns: List<Instant> get() = (0 until VISIBLE_COLUMNS).map { windowStart.plus(COLUMN.multipliedBy(it.toLong())) }

    val visibleRows: IntRange get() = topRow until minOf(channels.size, topRow + ROWS_ON_SCREEN)

    /** Every cell of a row from [origin] to [limit]: programs clipped to that range, gaps as empty columns. */
    fun cells(row: Int): List<GuideCell> {
        val cells = mutableListOf<GuideCell>()
        var mark = origin
        val programs = channels.getOrNull(row)?.programs.orEmpty()
            .map { Triple(Instant.parse(it.startTime), Instant.parse(it.endTime), it) }
            .sortedBy { it.first }
        for ((start, end, program) in programs) {
            val from = maxOf(start, mark)
            val to = minOf(end, limit)
            if (!to.isAfter(from)) continue
            addEmpty(cells, mark, from)
            cells += GuideCell(from, to, program)
            mark = to
        }
        addEmpty(cells, mark, limit)
        return cells
    }

    /** Empty time split at column boundaries, so moving through it steps one column at a time. */
    private fun addEmpty(cells: MutableList<GuideCell>, from: Instant, to: Instant) {
        var start = from
        while (start.isBefore(to)) {
            val next = minOf(floorToColumn(start).plus(COLUMN), to)
            cells += GuideCell(start, next, null)
            start = next
        }
    }

    /** The cells of a row that show in the visible window, clipped to it. */
    fun visibleCells(row: Int): List<GuideCell> = cells(row)
        .filter { it.end.isAfter(windowStart) && it.start.isBefore(windowEnd) }
        .map { it.copy(start = maxOf(it.start, windowStart), end = minOf(it.end, windowEnd)) }

    fun focused(): GuideCell? = cells(focusRow).firstOrNull { focusTime in it }

    val focusedChannel: GuideChannel? get() = channels.getOrNull(focusRow)

    fun moveRow(delta: Int): GuideGrid {
        if (channels.isEmpty()) return this
        val row = (focusRow + delta).coerceIn(0, channels.lastIndex)
        val top = when {
            row < topRow -> row
            row >= topRow + ROWS_ON_SCREEN -> row - ROWS_ON_SCREEN + 1
            else -> topRow
        }
        return copy(focusRow = row, topRow = top)
    }

    /**
     * Right (+1) to the next cell, left (−1) to the previous one, never outside [origin, limit).
     * A cell running past the edge of the window (a movie, or a whole day off air) scrolls the
     * window one column first, so time always moves, as on a cable box.
     */
    fun moveTime(delta: Int): GuideGrid {
        val row = cells(focusRow)
        val index = row.indexOfFirst { focusTime in it }
        val cell = row.getOrNull(index) ?: return this
        if (delta > 0) {
            if (cell.end.isAfter(windowEnd)) return shifted(+1, cell)
            val next = row.getOrNull(index + 1) ?: return this
            return copy(focusTime = next.start).scrolledTo(next.start)
        }
        if (cell.start.isBefore(windowStart)) return shifted(-1, cell)
        val previous = row.getOrNull(index - 1) ?: return this
        val time = maxOf(previous.start, windowStart.minus(COLUMN))
        return copy(focusTime = time).scrolledTo(time)
    }

    /** The window one column later or earlier, the focus staying in [cell] where it shows. */
    private fun shifted(direction: Int, cell: GuideCell): GuideGrid {
        val start = windowStart.plus(COLUMN.multipliedBy(direction.toLong())).coerceIn(origin, limit.minus(VISIBLE))
        return copy(windowStart = start, focusTime = maxOf(cell.start, start))
    }

    private fun scrolledTo(time: Instant): GuideGrid {
        var start = windowStart
        while (!time.isBefore(start.plus(VISIBLE))) start = start.plus(COLUMN)
        while (time.isBefore(start)) start = start.minus(COLUMN)
        val latest = limit.minus(VISIBLE)
        return copy(windowStart = start.coerceIn(origin, latest))
    }

    /** Where the focused cell sits against [now]: on now, the next one, later, or already over. */
    fun focusWhen(now: Instant): String {
        val cell = focused() ?: return "none"
        val row = cells(focusRow)
        val current = row.indexOfFirst { now in it }
        val index = row.indexOf(cell)
        return when {
            index == current || now in cell -> "now"
            current >= 0 && index == current + 1 -> "next"
            cell.start.isAfter(now) -> "later"
            else -> "past"
        }
    }

    /** Hours from [now] to the end of the visible window (the acceptance driver reads it). */
    fun hoursAheadOf(now: Instant): Double = Duration.between(now, windowEnd).toMillis() / 3_600_000.0

    companion object {
        val COLUMN: Duration = Duration.ofMinutes(30)
        const val VISIBLE_COLUMNS = 6
        val VISIBLE: Duration = COLUMN.multipliedBy(VISIBLE_COLUMNS.toLong())
        val AHEAD: Duration = Duration.ofHours(24)
        const val ROWS_ON_SCREEN = 6

        fun floorToColumn(time: Instant): Instant {
            val minutes = time.truncatedTo(ChronoUnit.MINUTES)
            val minute = minutes.atZone(ZoneOffset.UTC).minute
            return minutes.minus(Duration.ofMinutes((minute % 30).toLong()))
        }

        /** A Guide opened at [now], focused on the program airing now on [channel] (or the first row). */
        fun openAt(now: Instant, channels: List<GuideChannel>, channel: Int?): GuideGrid {
            val origin = floorToColumn(now)
            val row = channels.indexOfFirst { it.number == channel }.coerceAtLeast(0)
            return GuideGrid(origin, channels, focusTime = now).moveRow(row)
        }
    }
}
