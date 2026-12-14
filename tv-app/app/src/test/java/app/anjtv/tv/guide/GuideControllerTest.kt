package app.anjtv.tv.guide

import app.anjtv.tv.data.AnjtvApi
import app.anjtv.tv.data.ChannelList
import app.anjtv.tv.data.CodeRequest
import app.anjtv.tv.data.CodeRequestAnswer
import app.anjtv.tv.data.Guide
import app.anjtv.tv.data.GuideChannel
import app.anjtv.tv.data.GuideProgram
import app.anjtv.tv.data.InviteRedemption
import app.anjtv.tv.data.InviteRedemptionRequest
import app.anjtv.tv.data.Me
import app.anjtv.tv.data.MyDevices
import app.anjtv.tv.data.NowPlaying
import app.anjtv.tv.data.Pairing
import app.anjtv.tv.data.ServerClock
import java.time.Duration
import java.time.Instant
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import retrofit2.Response

// REQ-042 (SPEC-006), REQ-037: the Guide header's "My anjtv" and "Subtitles" buttons.
class GuideControllerTest {
    private val now = Instant.parse("2026-12-14T20:10:00Z")
    private val switched = mutableListOf<Boolean>()

    private fun program(title: String) = GuideProgram(title = title, startTime = now.minus(Duration.ofMinutes(10)).toString(),
        endTime = now.plus(Duration.ofMinutes(20)).toString())

    private val guide = Guide(now.toString(), now.toString(), listOf(
        GuideChannel(2, "Sitcom Gold", true, listOf(program("A"))),
        GuideChannel(3, "Star Trek", true, listOf(program("B"))),
    ))

    /** An open Guide focused on the first row; the fake API answers at once, so it loads synchronously. */
    private fun openGuide(): GuideController {
        val controller = GuideController(FakeApi(guide), CoroutineScope(Dispatchers.Unconfined), ServerClock { now },
            onUnauthorized = {}, onSubtitles = { switched += it })
        controller.open(2)
        return controller
    }

    @Test
    fun upFromTheFirstRowStillFocusesMyAnjtv() {
        val controller = openGuide()
        controller.moveRow(-1)
        assertTrue(controller.accountFocused)
        assertFalse(controller.subtitlesFocused)
    }

    @Test
    fun rightFromMyAnjtvFocusesSubtitlesAndLeftGoesBack() {
        val controller = openGuide()
        controller.moveRow(-1)
        controller.moveTime(+1)
        assertTrue(controller.subtitlesFocused)
        assertFalse(controller.accountFocused)
        controller.moveTime(+1) // nothing further right
        assertTrue(controller.subtitlesFocused)
        controller.moveTime(-1)
        assertTrue(controller.accountFocused)
        assertFalse(controller.subtitlesFocused)
    }

    @Test
    fun downFromSubtitlesReturnsToTheGrid() {
        val controller = openGuide()
        controller.moveRow(-1)
        controller.moveTime(+1)
        controller.moveRow(+1)
        assertFalse(controller.subtitlesFocused)
        assertFalse(controller.accountFocused)
        assertEquals(2, controller.grid?.focusedChannel?.number)
    }

    @Test
    fun toggleFlipsTheSettingAndReportsIt() {
        val controller = openGuide()
        controller.showSubtitles(false)
        controller.toggleSubtitles()
        assertTrue(controller.subtitlesOn)
        controller.toggleSubtitles()
        assertFalse(controller.subtitlesOn)
        assertEquals(listOf(true, false), switched)
    }

    @Test
    fun closingForgetsTheHeaderFocus() {
        val controller = openGuide()
        controller.moveRow(-1)
        controller.moveTime(+1)
        controller.close()
        controller.open(2)
        controller.moveRow(-1) // Up from the first row lands on "My anjtv" again, not "Subtitles"
        assertTrue(controller.accountFocused)
        assertFalse(controller.subtitlesFocused)
    }

    private class FakeApi(private val guide: Guide) : AnjtvApi {
        override suspend fun guide(startTime: String, hours: Int): Guide = guide
        override suspend fun startPairing(): Pairing = error("not used")
        override suspend fun pairing(pairingId: String): Pairing = error("not used")
        override suspend fun redeemInvite(request: InviteRedemptionRequest): InviteRedemption = error("not used")
        override suspend fun requestCode(request: CodeRequest): CodeRequestAnswer = error("not used")
        override suspend fun me(): Me = error("not used")
        override suspend fun myDevices(): MyDevices = error("not used")
        override suspend fun unpair(deviceId: String): Response<Unit> = error("not used")
        override suspend fun requestMyCode(): CodeRequestAnswer = error("not used")
        override suspend fun channels(): ChannelList = error("not used")
        override suspend fun nowPlaying(channelNumber: Int): NowPlaying = error("not used")
    }
}
