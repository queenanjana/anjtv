package app.anjtv.tv.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Text
import app.anjtv.tv.data.GuideProgram
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

/** Details of a future program, over the Guide (REQ-019); times in the TV's own time zone. */
@Composable
fun ProgramDetails(program: GuideProgram, channel: String, modifier: Modifier = Modifier) {
    val zone = ZoneId.systemDefault()
    val day = DateTimeFormatter.ofPattern("EEE").withZone(zone)
    val clock = DateTimeFormatter.ofLocalizedTime(FormatStyle.SHORT).withZone(zone)
    val start = Instant.parse(program.startTime)
    Column(
        modifier
            .fillMaxWidth()
            .padding(horizontal = 96.dp, vertical = 48.dp)
            .background(Color(0xF21B2A8C))
            .border(3.dp, Color(0xFFFFC400))
            .padding(32.dp)
            .testTag(Screens.PROGRAM_DETAILS),
    ) {
        Text(program.title, color = Color(0xFFFFC400), fontSize = 40.sp, fontWeight = FontWeight.Bold)
        detailsLine(program)?.let { Text(it, color = Color.White, fontSize = 26.sp) }
        Text("$channel · ${day.format(start)} ${clock.format(start)} – ${clock.format(Instant.parse(program.endTime))}",
            color = Color(0xFFCCD3FF), fontSize = 24.sp)
        program.summary?.takeIf { it.isNotBlank() }?.let {
            Text(it, color = Color.White, fontSize = 22.sp, maxLines = 6, modifier = Modifier.padding(top = 16.dp))
        }
        Text("OK or Back to return to the guide", color = Color(0xFFCCD3FF), fontSize = 18.sp,
            modifier = Modifier.padding(top = 16.dp))
    }
}

/** "Show · S1 E2 · 1990", leaving out what isn't known; null when nothing is. */
fun detailsLine(program: GuideProgram): String? {
    val episode = listOfNotNull(program.seasonNumber?.let { "S$it" }, program.episodeNumber?.let { "E$it" })
        .joinToString(" ").ifEmpty { null }
    return listOfNotNull(program.showTitle?.takeIf { it != program.title }, episode, program.year?.toString())
        .joinToString(" · ").ifEmpty { null }
}
