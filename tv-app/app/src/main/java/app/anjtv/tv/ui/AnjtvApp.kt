package app.anjtv.tv.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.ExperimentalComposeUiApi
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.testTagsAsResourceId
import androidx.tv.material3.MaterialTheme

/** Screen names, used as test tags and in the debug state the adb test driver reads. */
object Screens {
    const val SETUP = "Setup"
    const val LIVE_TV = "LiveTv"
    const val NO_SIGNAL = "NoSignal"
    const val CHANNEL_BANNER = "ChannelBanner"
    const val GUIDE = "Guide"
    const val PROGRAM_DETAILS = "ProgramDetails"
    const val ACCOUNT_MENU = "AccountMenu"
}

@OptIn(ExperimentalComposeUiApi::class)
@Composable
fun AnjtvApp(controller: AppController) {
    MaterialTheme {
        Box(Modifier.fillMaxSize().background(Color.Black).semantics { testTagsAsResourceId = true }) {
            when (val screen = controller.screen) {
                Screen.Loading -> Unit
                is Screen.Setup -> SetupScreen(screen, controller::submitBackendAddress, controller::submitInviteCode,
                    controller::requestNewCode)
                is Screen.LiveTv -> LiveTvScreen(screen.live)
            }
        }
    }
}
