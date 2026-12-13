package app.anjtv.tv.ui

import retrofit2.HttpException

/** What Setup fills in (REQ-016): the address used last, else the one this build was made for. */
fun initialBackendAddress(saved: String?, buildDefault: String): String = saved ?: buildDefault

/** An invite code as typed with a remote: spaces and dashes dropped, upper case (REQ-034). */
fun normalizeInviteCode(typed: String): String = typed.filterNot { it.isWhitespace() || it == '-' }.uppercase()

/** What Setup says when the backend refuses an invite code, or can't be reached (REQ-016). */
fun inviteRefusalMessage(error: Throwable, backendUrl: String): String {
    val http = error as? HttpException ?: return "Can't reach $backendUrl. Check the address and try again."
    return when (http.code()) {
        429 -> {
            val seconds = http.response()?.headers()?.get("Retry-After")?.toLongOrNull()
            val minutes = seconds?.let { maxOf(1L, (it + 59) / 60) }
            if (minutes == null) "Too many tries. Wait a few minutes, then try again."
            else "Too many tries. Wait $minutes minute${if (minutes == 1L) "" else "s"}, then try again."
        }
        400, 422 -> "That code didn't work. Check it, or ask for a new invite."
        else -> "The server couldn't take the code (error ${http.code()}). Try again."
    }
}
