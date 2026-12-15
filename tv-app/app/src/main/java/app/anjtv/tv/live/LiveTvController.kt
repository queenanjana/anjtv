package app.anjtv.tv.live

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.anjtv.tv.DebugState
import app.anjtv.tv.account.AccountController
import app.anjtv.tv.data.AnjtvApi
import app.anjtv.tv.data.Channel
import app.anjtv.tv.data.Program
import app.anjtv.tv.data.Segment
import app.anjtv.tv.data.ServerClock
import app.anjtv.tv.data.isUnauthorized
import app.anjtv.tv.guide.GuideController
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import okhttp3.OkHttpClient

/** Live TV (REQ-017): tunes a channel at its live position and keeps the queue topped up. */
class LiveTvController(
    context: Context,
    client: OkHttpClient,
    private val api: AnjtvApi,
    private val backendUrl: String,
    private val scope: CoroutineScope,
    private val onUnauthorized: () -> Unit,
    private val onTuned: suspend (Int) -> Unit,
    private val onSubtitles: suspend (Boolean) -> Unit,
    private val clock: ServerClock = ServerClock(),
) {
    var channels by mutableStateOf<List<Channel>>(emptyList())
        private set
    var channel by mutableStateOf<Channel?>(null)
        private set
    var program by mutableStateOf<Program?>(null)
        private set
    var failed by mutableStateOf(false)
        private set

    var typedDigits by mutableStateOf("")
        private set
    var banner by mutableStateOf<BannerText?>(null)
        private set

    private var tuneJob: Job? = null
    private var digitJob: Job? = null
    private var bannerJob: Job? = null
    private val digits = DigitEntry()
    private var debugJob: Job? = null
    private var watchJob: Job? = null
    private var refreshJob: Job? = null
    private var preferred: Int? = null
    private val cursor = TuneCursor()

    /** The Guide (REQ-019), drawn over live TV while open. */
    val guide = GuideController(api, scope, clock, onUnauthorized, onSubtitles = ::setSubtitles)

    /** "My anjtv" (REQ-037), opened from the top of the Guide. */
    val account = AccountController(api, scope, onUnauthorized)

    fun now() = clock.now()

    fun openGuide() = guide.open(channel?.number)

    /** Back from "My anjtv": the Guide again. */
    fun closeAccount() {
        account.close()
        openGuide()
    }

    fun closeGuide() {
        guide.close()
        DebugState["screen"] = if (failed) "NoSignal" else "LiveTv"
    }

    /**
     * OK in the Guide (REQ-019): tune a program on now; a future one shows its details; "My anjtv"
     * opens; "Subtitles" switches (REQ-042).
     */
    fun selectInGuide() {
        if (guide.subtitlesFocused) {
            guide.toggleSubtitles()
            return
        }
        if (guide.accountFocused) {
            guide.close()
            account.open()
            return
        }
        val number = guide.select() ?: return
        closeGuide()
        tune(number)
    }

    /** Straight away on the channel behind the Guide and every later one; saved for restarts (REQ-042). */
    private fun setSubtitles(on: Boolean) {
        player.setSubtitles(on)
        scope.launch { onSubtitles(on) }
    }

    val player = LivePlayer(context, client,
        onSegment = ::onSegment,
        onRunningLow = { scope.launch { topUp() } },
        onFailure = { unauthorized -> if (unauthorized) onUnauthorized() else fail() })

    /**
     * Load the line-up and tune `preferred` (the last channel watched), or the first channel, with
     * subtitles as last set (REQ-042).
     */
    fun start(preferred: Int?, subtitlesOn: Boolean) {
        this.preferred = preferred
        player.setSubtitles(subtitlesOn)
        guide.showSubtitles(subtitlesOn)
        tuneJob?.cancel()
        tuneJob = scope.launch {
            val list = call { api.channels().channels } ?: return@launch
            channels = list
            val target = list.firstOrNull { it.number == preferred } ?: list.firstOrNull() ?: return@launch
            launchTune(target)
        }
        debugJob = debugJob ?: scope.launch { reportDebugState() }
        watchJob = watchJob ?: scope.launch { watchBackend() }
        refreshJob = refreshJob ?: scope.launch { refreshQueue() }
    }

    /** Breaks moved after segments were queued are picked up within [REFRESH_MS] (REQ-017). */
    private suspend fun refreshQueue() {
        while (scope.isActive) {
            delay(REFRESH_MS)
            if (!failed) topUp()
        }
    }

    /**
     * REQ-020: check the backend every few seconds while playing (the player's buffer would hide an
     * outage for a while); after a failure, retry every 10 seconds and retune when it answers.
     */
    private suspend fun watchBackend() {
        while (scope.isActive) {
            if (!failed) {
                delay(HEARTBEAT_MS)
                call { api.channels() }?.let { channels = it.channels }
            } else {
                delay(RETRY_MS)
                val list = call { api.channels().channels } ?: continue
                channels = list
                val target = list.firstOrNull { it.number == (cursor.requested ?: preferred) } ?: list.firstOrNull()
                if (target != null) launchTune(target)
            }
        }
    }

    fun tune(number: Int) {
        channels.firstOrNull { it.number == number }?.let(::launchTune)
    }

    /** Only the latest tune runs: an older one is cancelled, and its late replies are dropped. */
    private fun launchTune(target: Channel) {
        val generation = cursor.request(target.number)
        tuneJob?.cancel()
        tuneJob = scope.launch { tuneNow(target, generation) }
    }

    /** CH+/CH− and D-pad up/down (REQ-018), stepping from the last channel asked for. */
    fun step(delta: Int) {
        cursor.step(channels, channel?.number, delta)?.let(::tune)
    }

    /** A digit key: tune the typed number after a 2-second pause (REQ-018). */
    fun digit(value: Int) {
        typedDigits = digits.add(value)
        digitJob?.cancel()
        digitJob = scope.launch {
            delay(DigitEntry.PAUSE_MS)
            typedDigits = ""
            digits.finish()?.let(::tune)
        }
    }

    private suspend fun tuneNow(target: Channel, generation: Long) {
        channel = target
        DebugState["channel"] = target.number.toString()
        onTuned(target.number) // remembered, so the app reopens on this channel (REQ-017)
        val nowPlaying = call { api.nowPlaying(target.number) } ?: return
        if (!cursor.isCurrent(generation)) return
        failed = false
        DebugState["screen"] = "LiveTv"
        program = nowPlaying.program
        player.tune(LivePlaylist.clips(nowPlaying, backendUrl, clock.now()))
        onSegment(nowPlaying.segment)
        showBanner(target)
    }

    /** The channel banner for 5 seconds after each tune (REQ-018). */
    private fun showBanner(target: Channel) {
        val text = BannerText.of(target, program)
        banner = text
        DebugState["banner"] = text.toString()
        DebugState["overlays"] = "ChannelBanner"
        bannerJob?.cancel()
        bannerJob = scope.launch {
            delay(BANNER_MS)
            banner = null
            DebugState["banner"] = null
            DebugState["overlays"] = null
        }
    }

    /** Refreshes the queue from now-playing (REQ-017): when it runs low, and every [REFRESH_MS]. */
    private suspend fun topUp() {
        val number = channel?.number ?: return
        val generation = cursor.generation
        val nowPlaying = call { api.nowPlaying(number) } ?: return
        // A channel change while this was loading: these clips belong to the old channel.
        if (!cursor.isCurrent(generation)) return
        player.apply(LivePlaylist.refresh(player.queuedClips, LivePlaylist.clips(nowPlaying, backendUrl, clock.now())))
    }

    private fun onSegment(segment: Segment) {
        DebugState["segment_end_time"] = segment.endTime
        DebugState["media_url"] = segment.mediaUrl
        if (segment.programTitle != program?.title) scope.launch { refreshProgram() }
    }

    private suspend fun refreshProgram() {
        val number = channel?.number ?: return
        val generation = cursor.generation
        val fresh = call { api.nowPlaying(number) }?.program ?: return
        if (cursor.isCurrent(generation)) program = fresh
    }

    private fun fail() {
        if (failed) return
        failed = true
        player.player.stop()
        banner = null
        DebugState["screen"] = "NoSignal"
        DebugState["playing"] = "false"
    }

    /** Runs an API call; a 401 sends the app to Setup, other failures mark the channel failed. */
    private suspend fun <T> call(block: suspend () -> T): T? =
        apiCall({ error -> if (error.isUnauthorized()) onUnauthorized() else fail() }, block)

    private suspend fun reportDebugState() {
        while (scope.isActive) {
            DebugState["position_ms"] = player.filePositionMs()?.toString()
            player.currentClip()?.let { DebugState["media_url"] = it.segment.mediaUrl }
            delay(250)
        }
    }

    fun release() {
        tuneJob?.cancel()
        digitJob?.cancel()
        bannerJob?.cancel()
        watchJob?.cancel()
        refreshJob?.cancel()
        debugJob?.cancel()
        account.close()
        player.release()
    }

    private companion object {
        const val BANNER_MS = 5_000L
        const val HEARTBEAT_MS = 5_000L
        const val RETRY_MS = 10_000L
        const val REFRESH_MS = 30_000L
    }
}
