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
        Text("GUIDE", color = GOLD, fontSize = 32.sp, fontWeight = FontWeight.Bold)
        val grid = guide.grid
        if (grid == null) {
            Text(guide.message ?: "", color = Color.White, fontSize = 28.sp, modifier = Modifier.padding(top = 24.dp))
            return@Column
        }
        BoxWithConstraints(Modifier.fillMaxWidth().padding(top = 8.dp)) {
            val perMinute = (maxWidth - CHANNEL_COLUMN) / GuideGrid.VISIBLE.toMinutes().toFloat()
            Column {
                TimeHeader(grid, perMinute)
                grid.visibleRows.forEach { row -> GuideRow(grid, row, perMinute) }
            }
            // Now: a red bar under the times, and the part of the window already aired shaded,
            // so the marker never covers a title.
            if (!now.isBefore(grid.windowStart) && now.isBefore(grid.windowEnd)) {
                val elapsed = perMinute * minutes(grid.windowStart, now)
                Box(Modifier.offset(x = CHANNEL_COLUMN + elapsed, y = HEADER_HEIGHT - 4.dp).width(perMinute * 6f)
                    .height(4.dp).background(NOW_RED))
                Box(Modifier.offset(x = CHANNEL_COLUMN, y = HEADER_HEIGHT).width(elapsed)
                    .height(ROW_HEIGHT * grid.visibleRows.count()).background(Color(0x59000000)))
            }
        }
    }
    val grid = guide.grid
    guide.details?.let { program ->
        val channel = grid?.focusedChannel?.let { "${it.number}  ${it.name}" } ?: ""
        Box(Modifier.fillMaxSize(), contentAlignment = Alignment.Center) { ProgramDetails(program, channel) }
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
private fun GuideRow(grid: GuideGrid, row: Int, perMinute: Dp) {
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
                ProgramCell(cell, isFocused, Modifier
                    .offset(x = perMinute * minutes(grid.windowStart, cell.start))
                    .width(perMinute * minutes(cell.start, cell.end)))
            }
        }
    }
}

@Composable
private fun ProgramCell(cell: GuideCell, focused: Boolean, modifier: Modifier) {
    Box(modifier.fillMaxHeight().padding(2.dp)
        .background(if (focused) GOLD else ROW_BLUE)
        .border(if (focused) 3.dp else 0.dp, Color.White)
        .padding(horizontal = 10.dp), contentAlignment = Alignment.CenterStart) {
        Text(cell.program?.title ?: "", color = if (focused) Color.Black else Color.White, fontSize = 16.sp,
            lineHeight = 18.sp, maxLines = 2, overflow = TextOverflow.Ellipsis)
    }
}

private fun minutes(from: Instant, to: Instant): Float = Duration.between(from, to).seconds / 60f
