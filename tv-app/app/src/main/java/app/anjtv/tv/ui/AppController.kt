package app.anjtv.tv.ui

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.anjtv.tv.BuildConfig
import app.anjtv.tv.DebugState
import app.anjtv.tv.data.CodeRequest
import app.anjtv.tv.data.InviteRedemptionRequest
import app.anjtv.tv.data.SavedPairing
import app.anjtv.tv.data.ServerClock
import app.anjtv.tv.data.Settings
import app.anjtv.tv.data.anjtvApi
import app.anjtv.tv.data.httpClient
import app.anjtv.tv.data.normalizeBackendUrl
import app.anjtv.tv.live.LiveTvController
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import retrofit2.HttpException

/** Which screen shows. Setup pairs the TV (REQ-016); LiveTv plays (REQ-017). */
sealed interface Screen {
    val tag: String

    data object Loading : Screen { override val tag = "Loading" }

    data class Setup(
        val backendUrl: String = "",
        val pairingCode: String? = null,
        val message: String? = null,
    ) : Screen { override val tag = Screens.SETUP }

    data class LiveTv(val live: LiveTvController) : Screen { override val tag = Screens.LIVE_TV }
}

class AppController(
    private val context: Context,
    private val settings: Settings,
    private val scope: CoroutineScope,
) {
    var screen by mutableStateOf<Screen>(Screen.Loading)
        private set
    private var pairingJob: Job? = null
    private var inviteJob: Job? = null
    private var pairingUrl: String? = null
    private var token: String? = null
    private var live: LiveTvController? = null

    private fun show(next: Screen) {
        screen = next
        DebugState["screen"] = next.tag
        val setup = next as? Screen.Setup
        DebugState["pairing_code"] = setup?.pairingCode
        DebugState["backend_address"] = setup?.backendUrl
        DebugState["setup_message"] = setup?.message
    }

    fun start() = scope.launch {
        show(Screen.Loading)
        val saved = settings.pairing()
        if (saved == null) show(Screen.Setup(setupAddress())) else connect(saved)
    }

    private suspend fun connect(saved: SavedPairing) {
        token = saved.token
        val clock = ServerClock()
        val client = httpClient(clock) { token }
        DebugState["device_id"] = saved.deviceId
        DebugState["debug_token"] = saved.token
        live?.release()
        val controller = LiveTvController(context, client, anjtvApi(saved.backendUrl, client), saved.backendUrl, scope,
            onUnauthorized = ::onUnauthorized, onTuned = settings::saveLastChannel,
            onSubtitles = settings::saveSubtitlesEnabled, clock = clock)
        live = controller
        show(Screen.LiveTv(controller))
        controller.start(settings.lastChannel(), settings.subtitlesEnabled())
    }

    /** The backend refused the token (revoked, REQ-016): forget it and pair again. */
    fun onUnauthorized() {
        scope.launch { forget() }
    }

    private suspend fun forget() {
        live?.release()
        live = null
        settings.forgetPairing()
        token = null
        DebugState["device_id"] = null
        DebugState["debug_token"] = null
        DebugState["channel"] = null
        show(Screen.Setup(setupAddress()))
    }

    private suspend fun setupAddress() = initialBackendAddress(settings.backendUrl(), BuildConfig.DEFAULT_BACKEND_URL)

    /** The Guide key: opens or closes the Guide on live TV (REQ-019); true when it was handled. */
    fun toggleGuide(): Boolean {
        val live = (screen as? Screen.LiveTv)?.live ?: return false
        if (live.guide.isOpen) live.closeGuide() else live.openGuide()
        return true
    }

    fun release() {
        live?.release()
    }

    fun submitBackendAddress(input: String) {
        val url = normalizeBackendUrl(input)
        if (url == null) {
            show(Screen.Setup(input, message = "Enter the server address, like 192.168.1.20"))
            return
        }
        // The IME's Go action and the Enter key can both submit the same address.
        if (pairingJob?.isActive == true && pairingUrl == url) return
        pairingJob?.cancel()
        pairingUrl = url
        pairingJob = scope.launch { pair(url) }
    }

    /** Email and emailed code (REQ-016, REQ-034): signs the TV in without the admin approving it. */
    fun submitInviteCode(typedEmail: String, typedCode: String) {
        val url = pairingUrl ?: return
        val email = normalizeEmail(typedEmail) ?: return setupMessage(ENTER_EMAIL)
        val code = normalizeInviteCode(typedCode)
        if (code.isEmpty()) return setupMessage(ENTER_CODE)
        // The IME's Go action and the Enter key can both submit the same code: send it once.
        if (inviteJob?.isActive == true) return
        inviteJob = scope.launch {
            val request = InviteRedemptionRequest(email, code)
            val result = runCatching { anjtvApi(url, httpClient { null }).redeemInvite(request) }
            val redeemed = result.getOrElse { error ->
                setupMessage(inviteRefusalMessage(error, url))
                return@launch
            }
            pairingJob?.cancel()
            settings.savePairing(url, redeemed.deviceId, redeemed.deviceToken)
            connect(SavedPairing(url, redeemed.deviceId, redeemed.deviceToken))
        }
    }

    /** "Send me a new code" with just an email (REQ-016, REQ-036). */
    fun requestNewCode(typedEmail: String) {
        val url = pairingUrl ?: return
        val email = normalizeEmail(typedEmail) ?: return setupMessage(ENTER_EMAIL)
        if (inviteJob?.isActive == true) return
        inviteJob = scope.launch {
            val error = runCatching { anjtvApi(url, httpClient { null }).requestCode(CodeRequest(email)) }.exceptionOrNull()
            setupMessage(codeRequestMessage(error, url))
        }
    }

    /** A message on Setup, only while Setup still shows (a sign-in may have moved on). */
    private fun setupMessage(text: String) {
        (screen as? Screen.Setup)?.let { show(it.copy(message = text)) }
    }

    private suspend fun pair(url: String) {
        val client = anjtvApi(url, httpClient { null })
        while (true) {
            val started = runCatching { client.startPairing() }.getOrElse {
                show(Screen.Setup(url, message = "Can't reach $url. Retrying…"))
                delay(RETRY_MS)
                continue
            }
            show(Screen.Setup(url, pairingCode = started.pairingCode))
            while (true) {
                delay(POLL_MS)
                val polled = runCatching { client.pairing(started.pairingId) }
                // 404: the backend no longer knows this pairing (e.g. its database was reset).
                if ((polled.exceptionOrNull() as? HttpException)?.code() == 404) break
                val state = polled.getOrNull() ?: continue
                val token = state.deviceToken
                if (token != null && state.deviceId != null) {
                    settings.savePairing(url, state.deviceId, token)
                    connect(SavedPairing(url, state.deviceId, token))
                    return
                }
                if (state.status == "expired" || state.status == "claimed") break // ask for a new code
            }
        }
    }

    private companion object {
        const val POLL_MS = 2_000L
        const val RETRY_MS = 10_000L
    }
}
