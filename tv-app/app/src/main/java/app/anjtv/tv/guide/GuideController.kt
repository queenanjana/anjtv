package app.anjtv.tv.guide

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.anjtv.tv.DebugState
import app.anjtv.tv.data.AnjtvApi
import app.anjtv.tv.data.ServerClock
import app.anjtv.tv.data.isUnauthorized
import java.time.Instant
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

/** Opens, loads and moves the Guide (REQ-019), fed by `GET /v1/guide` (REQ-013). */
class GuideController(
    private val api: AnjtvApi,
    private val scope: CoroutineScope,
    private val clock: ServerClock,
    private val onUnauthorized: () -> Unit,
) {
    var isOpen by mutableStateOf(false)
        private set
    var grid by mutableStateOf<GuideGrid?>(null)
        private set
    var message by mutableStateOf<String?>(null)
        private set

    private var loadJob: Job? = null

    /** Show the Guide, focused on what [channel] is airing now. */
    fun open(channel: Int?) {
        isOpen = true
        grid = null
        message = "Loading the guide…"
        DebugState["screen"] = SCREEN
        loadJob?.cancel()
        loadJob = scope.launch { load(channel) }
    }

    private suspend fun load(channel: Int?) {
        val now = clock.now()
        val origin = GuideGrid.floorToColumn(now)
        val hours = GuideGrid.AHEAD.toHours().toInt()
        val guide = runCatching { api.guide(origin.toString(), hours) }.getOrElse { error ->
            if (error.isUnauthorized()) onUnauthorized() else message = "The guide isn't available right now."
            return
        }
        message = if (guide.channels.isEmpty()) "No channels yet." else null
        show(GuideGrid.openAt(now, guide.channels, channel))
    }

    fun close() {
        loadJob?.cancel()
        isOpen = false
        grid = null
        listOf("rows", "column_minutes", "visible_hours", "now_marker", "window_start", "window_end",
            "hours_ahead").forEach { DebugState["guide_$it"] = null }
    }

    fun moveRow(delta: Int) = grid?.let { show(it.moveRow(delta)) }

    fun moveTime(delta: Int) = grid?.let { show(it.moveTime(delta)) }

    private fun show(next: GuideGrid) {
        grid = next
        report(next, clock.now())
    }

    /** What the adb acceptance driver reads about the grid (`anjtv.guide_*`). */
    private fun report(grid: GuideGrid, now: Instant) {
        DebugState["guide_rows"] = grid.channels.joinToString(",") { it.number.toString() }
        DebugState["guide_column_minutes"] = GuideGrid.COLUMN.toMinutes().toString()
        DebugState["guide_visible_hours"] = GuideGrid.VISIBLE.toHours().toString()
        DebugState["guide_now_marker"] = (!now.isBefore(grid.windowStart) && now.isBefore(grid.windowEnd)).toString()
        DebugState["guide_window_start"] = grid.windowStart.toString()
        DebugState["guide_window_end"] = grid.windowEnd.toString()
        DebugState["guide_hours_ahead"] = "%.2f".format(java.util.Locale.ROOT, grid.hoursAheadOf(now))
    }

    companion object {
        const val SCREEN = "Guide"
    }
}
