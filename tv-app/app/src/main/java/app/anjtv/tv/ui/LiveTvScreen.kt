package app.anjtv.tv.ui

import androidx.annotation.OptIn
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.util.UnstableApi
import androidx.media3.ui.PlayerView
import app.anjtv.tv.live.LiveTvController

/** Full-screen live video with no controls, like a cable box (REQ-017). */
@OptIn(UnstableApi::class)
@Composable
fun LiveTvScreen(live: LiveTvController) {
    AndroidView(
        factory = { context ->
            PlayerView(context).apply {
                useController = false
                keepScreenOn = true
                player = live.player.player
            }
        },
        modifier = Modifier.fillMaxSize().testTag(Screens.LIVE_TV),
    )
}
