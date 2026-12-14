package app.anjtv.tv.guide

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.anjtv.tv.DebugState
import app.anjtv.tv.data.AnjtvApi
import app.anjtv.tv.data.GuideProgram
import app.anjtv.tv.data.ServerClock
import app.anjtv.tv.data.isUnauthorized
import app.anjtv.tv.ui.Screens
import java.time.Instant
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

/**
 * Opens, loads and moves the Guide (REQ-019), fed by `GET /v1/guide` (REQ-013). Its header holds
 * "My anjtv" (REQ-037) and the Subtitles switch (REQ-042), which calls [onSubtitles] when flipped.
 */
class GuideController(
    private val api: AnjtvApi,
    private val scope: CoroutineScope,
    private val clock: ServerClock,
    private val onUnauthorized: () -> Unit,
    private val onSubtitles: (Boolean) -> Unit = {},
) {
    var isOpen by mutableStateOf(false)
        private set
    var grid by mutableStateOf<GuideGrid?>(null)
        private set
    var message by mutableStateOf<String?>(null)
        private set
    /** The future program whose details show over the Guide, if any. */
    var details by mutableStateOf<GuideProgram?>(null)
        private set
    /** "My anjtv" above the grid has the focus (REQ-037): Up from the first row reaches it. */
    var accountFocused by mutableStateOf(false)
        private set
    /** "Subtitles", right of "My anjtv" (REQ-042): Right from "My anjtv" reaches it. */
    var subtitlesFocused by mutableStateOf(false)
        private set
    var subtitlesOn by mutableStateOf(false)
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
        focusAccount(false)
        focusSubtitles(false)
        grid = null
        details = null
        listOf("rows", "column_minutes", "visible_hours", "now_marker", "window_start", "window_end",
            "hours_ahead", "focus_channel", "focus_when", "focus_title", "focus_label").forEach { DebugState["guide_$it"] = null }
    }

    /**
     * OK on the focused cell: a program on now (or already over) returns its channel to tune;
     * a future one opens its details instead and returns null.
     */
    fun select(): Int? {
        val current = grid ?: return null
        val cell = current.focused() ?: return null
        val channel = current.focusedChannel?.number ?: return null
        if (!cell.start.isAfter(clock.now())) return channel
        details = cell.program ?: return null // an empty future slot has nothing to show
        DebugState["screen"] = DETAILS_SCREEN
        return null
    }

    fun closeDetails() {
        details = null
        DebugState["screen"] = SCREEN
    }

    fun moveRow(delta: Int) {
        val current = grid ?: return
        when {
            accountFocused || subtitlesFocused -> if (delta > 0) {
                focusAccount(false)
                focusSubtitles(false)
            }
            delta < 0 && current.focusRow == 0 -> focusAccount(true)
            else -> show(current.moveRow(delta))
        }
    }

    /** Left/Right: through time in the grid, or between the header buttons. */
    fun moveTime(delta: Int) {
        when {
            accountFocused -> if (delta > 0) {
                focusAccount(false)
                focusSubtitles(true)
            }
            subtitlesFocused -> if (delta < 0) {
                focusSubtitles(false)
                focusAccount(true)
            }
            else -> grid?.let { show(it.moveTime(delta)) }
        }
    }

    /** OK on "Subtitles": flip it; [onSubtitles] saves it and tells the player (REQ-042). */
    fun toggleSubtitles() {
        showSubtitles(!subtitlesOn)
        onSubtitles(subtitlesOn)
    }

    /** The setting as saved, for the button's label. */
    fun showSubtitles(on: Boolean) {
        subtitlesOn = on
    }

    private fun focusAccount(on: Boolean) {
        accountFocused = on
        DebugState["guide_focus_account"] = if (on) "true" else null
    }

    private fun focusSubtitles(on: Boolean) {
        subtitlesFocused = on
        DebugState["guide_focus_subtitles"] = if (on) "true" else null
    }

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
        DebugState["guide_focus_channel"] = grid.focusedChannel?.number?.toString()
        DebugState["guide_focus_when"] = grid.focusWhen(now)
        DebugState["guide_focus_title"] = grid.focused()?.program?.title ?: ""
        DebugState["guide_focus_label"] = grid.focused()?.label ?: ""
    }

    companion object {
        const val SCREEN = Screens.GUIDE
        const val DETAILS_SCREEN = Screens.PROGRAM_DETAILS
    }
}
