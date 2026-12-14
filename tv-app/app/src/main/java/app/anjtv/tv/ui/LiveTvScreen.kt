package app.anjtv.tv.ui

import androidx.activity.compose.BackHandler
import androidx.annotation.OptIn
import androidx.compose.foundation.focusable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Text
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.viewinterop.AndroidView
import androidx.media3.common.util.UnstableApi
import androidx.media3.ui.PlayerView
import app.anjtv.tv.live.LiveTvController

/** Full-screen live video with no controls, like a cable box (REQ-017); channel keys (REQ-018); Guide (REQ-019);
 * "My anjtv" (REQ-037). */
@OptIn(UnstableApi::class)
@Composable
fun LiveTvScreen(live: LiveTvController) {
    val focus = remember { FocusRequester() }
    Box(
        Modifier
            .fillMaxSize()
            .testTag(Screens.LIVE_TV)
            .focusRequester(focus)
            .focusable()
            .onKeyEvent { event -> event.type == KeyEventType.KeyDown && handleKey(live, event.key) },
    ) {
        AndroidView(
            factory = { context ->
                PlayerView(context).apply {
                    useController = false
                    keepScreenOn = true
                    isFocusable = false // keys go to the channel handler, not the player
                    player = live.player.player
                }
            },
            modifier = Modifier.fillMaxSize(),
        )
        if (live.failed) NoSignalScreen()
        if (live.account.isOpen) AccountMenu(live.account)
        else if (live.guide.isOpen) GuideScreen(live.guide, live::now)
        else live.banner?.let { ChannelBanner(it, Modifier.align(Alignment.BottomCenter)) }
        if (live.typedDigits.isNotEmpty()) {
            Text(live.typedDigits, color = Color(0xFF33FF66), fontSize = 64.sp, fontFamily = FontFamily.Monospace,
                modifier = Modifier.align(Alignment.TopEnd).padding(48.dp))
        }
    }
    BackHandler(enabled = live.account.isOpen) { live.closeAccount() }
    BackHandler(enabled = live.guide.isOpen) {
        if (live.guide.details != null) live.guide.closeDetails() else live.closeGuide()
    }
    LaunchedEffect(Unit) { focus.requestFocus() }
}

private val DIGIT_KEYS = listOf(Key.Zero, Key.One, Key.Two, Key.Three, Key.Four, Key.Five, Key.Six, Key.Seven,
    Key.Eight, Key.Nine)
private val NUMPAD_KEYS = listOf(Key.NumPad0, Key.NumPad1, Key.NumPad2, Key.NumPad3, Key.NumPad4, Key.NumPad5,
    Key.NumPad6, Key.NumPad7, Key.NumPad8, Key.NumPad9)

private val GUIDE_KEYS = listOf(Key.Guide, Key.Menu)
private val SELECT_KEYS = listOf(Key.DirectionCenter, Key.Enter, Key.NumPadEnter)

private fun handleKey(live: LiveTvController, key: Key): Boolean = when {
    live.account.isOpen -> handleAccountKey(live, key)
    live.guide.isOpen -> handleGuideKey(live, key)
    else -> handleLiveKey(live, key)
}

/** In "My anjtv" (REQ-037): Up/Down choose, OK selects, Guide/Menu close it (Back too). */
private fun handleAccountKey(live: LiveTvController, key: Key): Boolean {
    when (key) {
        Key.DirectionUp -> live.account.move(-1)
        Key.DirectionDown -> live.account.move(+1)
        in SELECT_KEYS -> live.account.select()
        in GUIDE_KEYS -> live.closeAccount()
        Key.Back -> return false // the BackHandler closes it
        else -> Unit
    }
    return true
}

/** In the Guide: arrows move, OK selects, Guide/Menu close it (Back too, through the BackHandler). */
private fun handleGuideKey(live: LiveTvController, key: Key): Boolean {
    if (live.guide.details != null) {
        when (key) {
            in SELECT_KEYS -> live.guide.closeDetails()
            in GUIDE_KEYS -> live.closeGuide()
            Key.Back -> return false // the BackHandler closes the details
            else -> Unit // the grid stays put while details show
        }
        return true
    }
    when (key) {
        in SELECT_KEYS -> live.selectInGuide()
        Key.DirectionUp -> live.guide.moveRow(-1)
        Key.DirectionDown -> live.guide.moveRow(+1)
        Key.DirectionLeft -> live.guide.moveTime(-1)
        Key.DirectionRight -> live.guide.moveTime(+1)
        in GUIDE_KEYS -> live.closeGuide()
        else -> return false
    }
    return true
}

private fun handleLiveKey(live: LiveTvController, key: Key): Boolean {
    when (key) {
        in GUIDE_KEYS, in SELECT_KEYS -> live.openGuide()
        Key.ChannelUp, Key.DirectionUp -> live.step(+1)
        Key.ChannelDown, Key.DirectionDown -> live.step(-1)
        in DIGIT_KEYS -> live.digit(DIGIT_KEYS.indexOf(key))
        in NUMPAD_KEYS -> live.digit(NUMPAD_KEYS.indexOf(key))
        else -> return false
    }
    return true
}
