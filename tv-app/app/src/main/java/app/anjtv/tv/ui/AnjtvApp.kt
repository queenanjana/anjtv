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

/** Screen names, used as test tags and in the debug state the adb test driver reads. */
object Screens {
    const val SETUP = "Setup"
    const val LIVE_TV = "LiveTv"
    const val NO_SIGNAL = "NoSignal"
    const val CHANNEL_BANNER = "ChannelBanner"
}

@OptIn(ExperimentalComposeUiApi::class)
@Composable
fun AnjtvApp(controller: AppController) {
    MaterialTheme {
        Box(Modifier.fillMaxSize().background(Color.Black).semantics { testTagsAsResourceId = true }) {
            when (val screen = controller.screen) {
                Screen.Loading -> Unit
                is Screen.Setup -> SetupScreen(screen, controller::submitBackendAddress)
                is Screen.LiveTv -> LiveTvPlaceholder()
            }
        }
    }
}

// Replaced by the player in SPEC-001-UC-019.
@Composable
private fun LiveTvPlaceholder() {
    Box(Modifier.fillMaxSize().testTag(Screens.LIVE_TV), contentAlignment = Alignment.Center) {
        Text("Connected", color = Color.White, style = MaterialTheme.typography.displaySmall)
    }
}
