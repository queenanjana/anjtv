package app.anjtv.tv.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.testTagsAsResourceId
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.Text

/** Screen names, used as test tags so the adb test driver can tell which screen is showing. */
object Screens {
    const val SETUP = "Setup"
    const val LIVE_TV = "LiveTv"
    const val NO_SIGNAL = "NoSignal"
    const val CHANNEL_BANNER = "ChannelBanner"
}

@OptIn(ExperimentalComposeUiApi::class)
@Composable
fun AnjtvApp() {
    MaterialTheme {
        Box(
            Modifier
                .fillMaxSize()
                .background(Color.Black)
                // Exposes test tags as resource ids, so UI Automator can find screens over adb.
                .semantics { testTagsAsResourceId = true },
        ) {
            SetupPlaceholder()
        }
    }
}

@Composable
private fun SetupPlaceholder() {
    Box(Modifier.fillMaxSize().testTag(Screens.SETUP), contentAlignment = Alignment.Center) {
        Text("anjtv", color = Color.White, style = MaterialTheme.typography.displayMedium)
    }
}
