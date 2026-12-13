package app.anjtv.tv.ui

import retrofit2.HttpException

/** What Setup fills in (REQ-016): the address used last, else the one this build was made for. */
fun initialBackendAddress(saved: String?, buildDefault: String): String = saved ?: buildDefault

/** An invite code as typed with a remote: spaces and dashes dropped, upper case (REQ-034). */
fun normalizeInviteCode(typed: String): String = typed.filterNot { it.isWhitespace() || it == '-' }.uppercase()

/** An email address as typed: trimmed; null when it can't be one (REQ-016). */
fun normalizeEmail(typed: String): String? {
    val text = typed.trim()
    val at = text.indexOf('@')
    val plausible = at > 0 && at == text.lastIndexOf('@') && '.' in text.substring(at + 1) && text.none { it.isWhitespace() }
    return text.takeIf { plausible }
}

const val NO_MATCH_MESSAGE = "That email and code don't match an invitation. Check them, or send yourself a new code."
const val CODE_ON_ITS_WAY = "If that email is registered, a code is on its way"
const val ENTER_EMAIL = "Enter your email address, like name@example.com"
const val ENTER_CODE = "Enter the code from your email, or choose Send me a new code"

/** "Too many tries" with the wait from Retry-After, in minutes (REQ-016, REQ-036). */
fun waitMessage(error: HttpException, what: String = "tries"): String {
    val seconds = error.response()?.headers()?.get("Retry-After")?.toLongOrNull()
    val minutes = seconds?.let { maxOf(1L, (it + 59) / 60) }
    return if (minutes == null) "Too many $what. Wait a few minutes, then try again."
    else "Too many $what. Wait $minutes minute${if (minutes == 1L) "" else "s"}, then try again."
}

/** What Setup says when the backend refuses an email and code, or can't be reached (REQ-016). */
fun inviteRefusalMessage(error: Throwable, backendUrl: String): String {
    val http = error as? HttpException ?: return "Can't reach $backendUrl. Check the address and try again."
    return when (http.code()) {
        429 -> waitMessage(http)
        400, 422 -> NO_MATCH_MESSAGE
        else -> "The server couldn't take the code (error ${http.code()}). Try again."
    }
}

/** What Setup says after asking for a new code (REQ-016, REQ-036). */
fun codeRequestMessage(error: Throwable?, backendUrl: String): String {
    if (error == null) return CODE_ON_ITS_WAY
    val http = error as? HttpException ?: return "Can't reach $backendUrl. Check the address and try again."
    return if (http.code() == 429) waitMessage(http, "requests")
    else "The server couldn't send a code (error ${http.code()}). Try again."
}
