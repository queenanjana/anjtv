package app.anjtv.tv.account

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import app.anjtv.tv.DebugState
import app.anjtv.tv.data.AnjtvApi
import app.anjtv.tv.data.MyDevice
import app.anjtv.tv.data.isUnauthorized
import app.anjtv.tv.ui.Screens
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch
import retrofit2.HttpException

/**
 * "My anjtv" (REQ-037): the signed-in user's email and TVs, opened from the top of the Guide.
 * Items, top to bottom: "Send me a code for another TV", then "Unpair" for each TV.
 */
class AccountController(
    private val api: AnjtvApi,
    private val scope: CoroutineScope,
    private val onUnauthorized: () -> Unit,
) {
    var isOpen by mutableStateOf(false)
        private set
    var email by mutableStateOf<String?>(null)
        private set
    var devices by mutableStateOf<List<MyDevice>>(emptyList())
        private set
    var message by mutableStateOf<String?>(null)
        private set
    var focus by mutableStateOf(0)
        private set

    /** The focusable items' names, as the test driver chooses them. */
    val items: List<String> get() = listOf(SEND_CODE) + devices.map { UNPAIR + it.deviceId }

    private var job: Job? = null

    fun open() {
        isOpen = true
        focus = 0
        message = "Loading your account…"
        report()
        load()
    }

    fun close() {
        job?.cancel()
        isOpen = false
        email = null
        devices = emptyList()
        message = null
        listOf("account_email", "account_devices", "account_message", "account_focus").forEach { DebugState[it] = null }
    }

    fun move(delta: Int) {
        focus = (focus + delta).coerceIn(0, items.lastIndex)
        report()
    }

    /** OK on the focused item. */
    fun select() {
        val item = items.getOrNull(focus) ?: return
        if (item == SEND_CODE) sendCode() else unpair(item.removePrefix(UNPAIR))
    }

    private fun load() {
        job?.cancel()
        job = scope.launch {
            runCatching {
                email = api.me().email
                devices = api.myDevices().devices
            }.onFailure { return@launch fail(it, "Your account isn't available right now.") }
            message = null
            focus = focus.coerceIn(0, items.lastIndex)
            report()
        }
    }

    private fun sendCode() {
        if (job?.isActive == true) return
        job = scope.launch {
            message = runCatching { api.requestMyCode() }.fold(
                onSuccess = { "A code is on its way to ${it.email ?: email}" },
                onFailure = { error ->
                    if (error.isUnauthorized()) return@launch onUnauthorized()
                    tooManyMessage(error) ?: "The code couldn't be sent. Try again."
                },
            )
            report()
        }
    }

    private fun unpair(deviceId: String) {
        if (job?.isActive == true) return
        val isThis = devices.firstOrNull { it.deviceId == deviceId }?.isThisDevice == true
        job = scope.launch {
            val done = runCatching { api.unpair(deviceId) }.getOrElse { return@launch fail(it, "That TV couldn't be unpaired.") }
            if (isThis && done.isSuccessful) return@launch onUnauthorized() // this TV: back to Setup
            if (!done.isSuccessful && done.code() == 401) return@launch onUnauthorized()
            message = if (done.isSuccessful) "Unpaired." else "That TV couldn't be unpaired."
            load()
        }
    }

    private fun fail(error: Throwable, text: String) {
        if (error.isUnauthorized()) return onUnauthorized()
        message = text
        report()
    }

    /** What the adb acceptance driver reads (`anjtv.account_*`). */
    private fun report() {
        if (!isOpen) return // a reply that arrived after the menu closed
        DebugState["screen"] = Screens.ACCOUNT_MENU
        DebugState["account_email"] = email
        DebugState["account_devices"] = devices.joinToString(",") { it.deviceId }
        DebugState["account_message"] = message
        DebugState["account_focus"] = items.getOrNull(focus)
    }

    companion object {
        const val SEND_CODE = "SendCode"
        const val UNPAIR = "Unpair:"

        /** "Try again in N minutes" from a 429's Retry-After, else null. */
        fun tooManyMessage(error: Throwable): String? {
            val http = error as? HttpException ?: return null
            if (http.code() != 429) return null
            val seconds = http.response()?.headers()?.get("Retry-After")?.toLongOrNull()
            val minutes = seconds?.let { maxOf(1L, (it + 59) / 60) } ?: return "Too many codes. Try again later."
            return "Too many codes. Try again in $minutes minute${if (minutes == 1L) "" else "s"}."
        }
    }
}
