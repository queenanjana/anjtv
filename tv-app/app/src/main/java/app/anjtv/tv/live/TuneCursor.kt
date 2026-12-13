package app.anjtv.tv.live

import app.anjtv.tv.data.Channel
import kotlinx.coroutines.CancellationException

/**
 * The channel the viewer asked for last, ahead of the tune still loading (REQ-018). Fast CH+/CH−
 * presses step from it, not from the channel that finished tuning, so no press is lost; each
 * request starts a new generation, so a reply for an older tune is dropped instead of being
 * queued on the new channel (REQ-017).
 */
class TuneCursor {
    var requested: Int? = null
        private set
    var generation = 0L
        private set

    /** Record a tune of `number`; returns its generation. */
    fun request(number: Int): Long {
        requested = number
        return ++generation
    }

    fun isCurrent(generation: Long) = generation == this.generation

    /** The channel `delta` steps from the last one asked for (or `tuned`, before any request). */
    fun step(channels: List<Channel>, tuned: Int?, delta: Int): Int? =
        ChannelKeys.step(channels, requested ?: tuned, delta)
}

/**
 * Runs an API call; a failure goes to `onError` and returns null. A cancelled call (the viewer
 * changed channel again) is not a failure: it is rethrown, so it never shows No Signal (REQ-020).
 */
suspend fun <T> apiCall(onError: (Throwable) -> Unit, block: suspend () -> T): T? =
    try {
        block()
    } catch (cancelled: CancellationException) {
        throw cancelled
    } catch (error: Exception) {
        onError(error)
        null
    }
