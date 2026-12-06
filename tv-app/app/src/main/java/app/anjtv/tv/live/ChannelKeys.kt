package app.anjtv.tv.live

import app.anjtv.tv.data.Channel

/** Cable-box channel keys (REQ-018): up/down step through the line-up and wrap around. */
object ChannelKeys {
    fun step(channels: List<Channel>, current: Int?, delta: Int): Int? {
        if (channels.isEmpty()) return null
        val index = channels.indexOfFirst { it.number == current }
        val next = if (index < 0) 0 else Math.floorMod(index + delta, channels.size)
        return channels[next].number
    }
}

/** Digits typed on the remote (REQ-018); the channel tunes after a pause of [PAUSE_MS]. */
class DigitEntry(private val maxDigits: Int = 3) {
    var typed: String = ""
        private set

    /** Add a digit; returns the digits so far. A full entry starts over with the new digit. */
    fun add(digit: Int): String {
        typed = if (typed.length >= maxDigits) "$digit" else typed + digit
        return typed
    }

    /** The channel to tune once the pause has passed, clearing the entry. */
    fun finish(): Int? = typed.toIntOrNull().also { typed = "" }

    companion object {
        const val PAUSE_MS = 2_000L
    }
}
