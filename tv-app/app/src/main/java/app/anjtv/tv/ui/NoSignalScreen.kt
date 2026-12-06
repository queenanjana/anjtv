package app.anjtv.tv.ui

import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Text

private val BARS = listOf(0xFFC0C0C0, 0xFFC0C000, 0xFF00C0C0, 0xFF00C000, 0xFFC000C0, 0xFFC00000, 0xFF0000C0)
    .map { Color(it) }

/** Retro "technical difficulties" card over colour bars (REQ-020); the app retries on its own. */
@Composable
fun NoSignalScreen() {
    Box(Modifier.fillMaxSize().testTag(Screens.NO_SIGNAL)) {
        Canvas(Modifier.fillMaxSize()) {
            val width = size.width / BARS.size
            BARS.forEachIndexed { index, colour ->
                drawRect(colour, Offset(index * width, 0f), Size(width + 1f, size.height))
            }
        }
        Column(
            Modifier.align(Alignment.Center).background(Color(0xE6000000)).padding(horizontal = 64.dp, vertical = 40.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
        ) {
            Text("TECHNICAL DIFFICULTIES", color = Color.White, fontSize = 56.sp, fontWeight = FontWeight.Bold,
                fontFamily = FontFamily.Monospace)
            Text("Please stand by", color = Color(0xFFFFC400), fontSize = 32.sp, fontFamily = FontFamily.Monospace,
                textAlign = TextAlign.Center)
        }
    }
}
