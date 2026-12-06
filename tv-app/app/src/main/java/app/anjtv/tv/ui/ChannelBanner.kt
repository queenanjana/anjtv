package app.anjtv.tv.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Text
import app.anjtv.tv.live.BannerText

/** 90s cable-box banner along the bottom of the screen (REQ-018). */
@Composable
fun ChannelBanner(text: BannerText, modifier: Modifier = Modifier) {
    Column(
        modifier
            .fillMaxWidth()
            .padding(horizontal = 48.dp, vertical = 32.dp)
            .background(Brush.verticalGradient(listOf(Color(0xEE1B2A8C), Color(0xEE0A0F3C))))
            .border(3.dp, Color(0xFFFFC400))
            .padding(24.dp)
            .testTag(Screens.CHANNEL_BANNER),
    ) {
        Text(text.channel, color = Color(0xFFFFC400), fontSize = 40.sp, fontWeight = FontWeight.Bold)
        Text(text.title, color = Color.White, fontSize = 32.sp)
        Text(text.times, color = Color(0xFFCCD3FF), fontSize = 24.sp)
    }
}
