package app.anjtv.tv.data

import java.time.Instant
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import kotlin.math.abs
import okhttp3.Interceptor

/**
 * The backend's time, learned from the HTTP `Date` header of its responses (REQ-017). Segment
 * ends are times on the backend's clock, so a TV whose own clock is wrong (an emulator after the
 * host slept, a box without network time) would otherwise end clips at the wrong moment.
 * `Date` has whole-second precision, so a skew under [TOLERANCE_MS] keeps the device clock.
 */
class ServerClock(private val deviceNow: () -> Instant = Instant::now) {
    @Volatile
    private var offsetMs = 0L

    fun now(): Instant = deviceNow().plusMillis(offsetMs)

    /** Records the skew a response's `Date` header shows; a missing or bad header changes nothing. */
    fun observe(dateHeader: String?) {
        val server = parse(dateHeader) ?: return
        val skew = server.toEpochMilli() - deviceNow().toEpochMilli()
        offsetMs = if (abs(skew) < TOLERANCE_MS) 0 else skew
    }

    val interceptor = Interceptor { chain ->
        chain.proceed(chain.request()).also { observe(it.header("Date")) }
    }

    private fun parse(header: String?): Instant? = header?.let {
        runCatching { ZonedDateTime.parse(it, DateTimeFormatter.RFC_1123_DATE_TIME).toInstant() }.getOrNull()
    }

    private companion object {
        const val TOLERANCE_MS = 2_000L
    }
}
