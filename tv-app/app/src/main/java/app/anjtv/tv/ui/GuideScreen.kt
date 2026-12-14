package app.anjtv.tv.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Text
import app.anjtv.tv.guide.GuideCell
import app.anjtv.tv.guide.GuideController
import app.anjtv.tv.guide.GuideGrid
import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle
import kotlinx.coroutines.delay

private val NAVY = Color(0xF20A0F3C)
private val ROW_BLUE = Color(0xFF1B2A8C)
private val GOLD = Color(0xFFFFC400)
private val NOW_RED = Color(0xFFFF3B3B)
private val CHANNEL_COLUMN = 280.dp
private val ROW_HEIGHT = 56.dp
private val HEADER_HEIGHT = 40.dp
private const val MARKER_TICK_MS = 30_000L
private const val WRAP_MINUTES = 60f // narrower cells keep titles to one line, so words don't split

/** The full-screen cable-box Guide (REQ-019); times show in the TV's own time zone. */
@Composable
fun GuideScreen(guide: GuideController, clock: () -> Instant) {
    val now by produceState(clock()) {
        while (true) {
            delay(MARKER_TICK_MS)
            value = clock()
        }
    }
    Column(Modifier.fillMaxSize().background(NAVY).padding(horizontal = 48.dp, vertical = 24.dp).testTag(Screens.GUIDE)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("GUIDE", color = GOLD, fontSize = 32.sp, fontWeight = FontWeight.Bold)
            AccountButton(guide.accountFocused, Modifier.padding(start = 32.dp))
            SubtitlesButton(guide.subtitlesOn, guide.subtitlesFocused, Modifier.padding(start = 16.dp))
        }
        val grid = guide.grid
        if (grid == null) {
            Text(guide.message ?: "", color = Color.White, fontSize = 28.sp, modifier = Modifier.padding(top = 24.dp))
            return@Column
        }
        BoxWithConstraints(Modifier.fillMaxWidth().padding(top = 8.dp)) {
            val perMinute = (maxWidth - CHANNEL_COLUMN) / GuideGrid.VISIBLE.toMinutes().toFloat()
            Column {
                TimeHeader(grid, perMinute)
                grid.visibleRows.forEach { row -> GuideRow(grid, row, perMinute, now) }
            }
            // Now: a red "NOW" tab under the times; what has already aired is shaded in each cell,
            // so the marker never covers a title.
            if (!now.isBefore(grid.windowStart) && now.isBefore(grid.windowEnd)) {
                val x = CHANNEL_COLUMN + perMinute * minutes(grid.windowStart, now)
                Box(Modifier.offset(x = x, y = HEADER_HEIGHT - 8.dp).width(4.dp).height(8.dp).background(NOW_RED))
                Text("NOW", color = Color.White, fontSize = 12.sp, fontWeight = FontWeight.Bold,
                    modifier = Modifier.offset(x = x + 4.dp, y = HEADER_HEIGHT - 18.dp).background(NOW_RED)
                        .padding(horizontal = 4.dp))
            }
        }
    }
    val grid = guide.grid
    guide.details?.let { program ->
        val channel = grid?.focusedChannel?.let { "${it.number}  ${it.name}" } ?: ""
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { ProgramDetails(program, channel) }
    }
}

/** "My anjtv" (REQ-037): Up from the first row focuses it, OK opens the account menu. */
@Composable
private fun AccountButton(focused: Boolean, modifier: Modifier) {
    Box(modifier.background(if (focused) GOLD else ROW_BLUE).border(if (focused) 3.dp else 0.dp, Color.White)
        .padding(horizontal = 16.dp, vertical = 6.dp).testTag("MyAnjtv")) {
        Text("My anjtv", color = if (focused) Color.Black else Color.White, fontSize = 18.sp, fontWeight = FontWeight.Bold)
    }
}

/** "Subtitles: Off/On" (REQ-042): Right from "My anjtv" focuses it, OK switches it. */
@Composable
private fun SubtitlesButton(on: Boolean, focused: Boolean, modifier: Modifier) {
    Box(modifier.background(if (focused) GOLD else ROW_BLUE).border(if (focused) 3.dp else 0.dp, Color.White)
        .padding(horizontal = 16.dp, vertical = 6.dp).testTag("Subtitles")) {
        Text(if (on) "Subtitles: On" else "Subtitles: Off", color = if (focused) Color.Black else Color.White,
            fontSize = 18.sp, fontWeight = FontWeight.Bold)
    }
}

@Composable
private fun TimeHeader(grid: GuideGrid, perMinute: Dp) {
    val clock = DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT).withZone(ZoneId.systemDefault())
    Box(Modifier.fillMaxWidth().height(HEADER_HEIGHT)) {
        grid.columns.forEach { start ->
            Text(clock.format(start), color = GOLD, fontSize = 20.sp,
                modifier = Modifier.offset(x = CHANNEL_COLUMN + perMinute * minutes(grid.windowStart, start) + 8.dp)
                    .align(Alignment.CenterStart))
        }
    }
}

@Composable
private fun GuideRow(grid: GuideGrid, row: Int, perMinute: Dp, now: Instant) {
    val channel = grid.channels[row]
    val focused = grid.focused()
    Row(Modifier.fillMaxWidth().height(ROW_HEIGHT)) {
        Box(Modifier.width(CHANNEL_COLUMN).fillMaxHeight().padding(2.dp).background(ROW_BLUE).padding(horizontal = 12.dp),
            contentAlignment = Alignment.CenterStart) {
            Text("${channel.number}  ${channel.name}", color = GOLD, fontSize = 18.sp, fontWeight = FontWeight.Bold,
                maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
        Box(Modifier.fillMaxSize()) {
            grid.visibleCells(row).forEach { cell ->
                val isFocused = row == grid.focusRow && focused != null && cell.start in focused
                val aired = minutes(cell.start, minOf(now, cell.end)).coerceAtLeast(0f)
                val width = minutes(cell.start, cell.end)
                ProgramCell(cell, isFocused, aired / width, width >= WRAP_MINUTES, Modifier
                    .offset(x = perMinute * minutes(grid.windowStart, cell.start))
                    .width(perMinute * width))
            }
        }
    }
}

@Composable
private fun ProgramCell(cell: GuideCell, focused: Boolean, airedFraction: Float, wrap: Boolean, modifier: Modifier) {
    Box(modifier.fillMaxHeight().padding(2.dp)
        .background(if (focused) GOLD else ROW_BLUE)
        .border(if (focused) 3.dp else 0.dp, Color.White), contentAlignment = Alignment.CenterStart) {
        if (!focused && airedFraction > 0f) {
            Box(Modifier.fillMaxHeight().fillMaxWidth(airedFraction).background(Color(0x59000000)))
        }
        Text(cell.label, color = if (focused) Color.Black else Color.White, fontSize = 16.sp,
            lineHeight = 18.sp, maxLines = if (wrap) 2 else 1, modifier = Modifier.padding(horizontal = 10.dp), overflow = TextOverflow.Ellipsis)
    }
}

private fun minutes(from: Instant, to: Instant): Float = Duration.between(from, to).seconds / 60f
