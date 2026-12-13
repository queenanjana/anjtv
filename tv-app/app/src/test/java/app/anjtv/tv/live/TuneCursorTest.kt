package app.anjtv.tv.live

import app.anjtv.tv.data.Channel
import kotlinx.coroutines.CompletableDeferred
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.launch
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

// REQ-018: fast CH+/CH− presses each move one channel, even while a tune is still loading.
// REQ-017 / REQ-020: a superseded tune never plays on, or knocks out, the channel tuned after it.
class TuneCursorTest {
    private val lineup = listOf(2, 3, 4, 5, 6).map { Channel(it, "Ch $it", true) }

    @Test
    fun fastPressesStepFromTheLastChannelAskedFor() {
        val cursor = TuneCursor()
        // Channel 2 finished tuning; three CH+ presses arrive before any of their tunes finish.
        repeat(3) { cursor.step(lineup, tuned = 2, delta = +1)?.let(cursor::request) }
        assertEquals(5, cursor.requested)
        assertEquals(4, cursor.step(lineup, tuned = 2, delta = -1))
    }

    @Test
    fun stepsFromTheTunedChannelBeforeAnyRequest() {
        assertEquals(3, TuneCursor().step(lineup, tuned = 2, delta = +1))
        assertNull(TuneCursor().requested)
    }

    @Test
    fun aNewerRequestMakesOlderGenerationsStale() {
        val cursor = TuneCursor()
        val first = cursor.request(2)
        val second = cursor.request(3)
        assertFalse(cursor.isCurrent(first))
        assertTrue(cursor.isCurrent(second))
        // Back to the same channel is still a new tune: replies for the earlier one are stale.
        val third = cursor.request(3)
        assertFalse(cursor.isCurrent(second))
        assertTrue(cursor.isCurrent(third))
    }

    @Test
    fun aCancelledCallIsNotAFailure() = runBlocking {
        val errors = mutableListOf<Throwable>()
        val started = CompletableDeferred<Unit>()
        val job = launch(Dispatchers.Default) {
            apiCall({ errors += it }) {
                started.complete(Unit)
                awaitCancellation()
            }
        }
        started.await()
        job.cancel()
        job.join()
        assertTrue("a cancelled tune must not show No Signal: $errors", errors.isEmpty())
    }

    @Test
    fun aFailedCallIsReportedAndReturnsNull() = runBlocking {
        val errors = mutableListOf<Throwable>()
        val result = apiCall<String>({ errors += it }) { throw IllegalStateException("backend down") }
        assertNull(result)
        assertEquals(1, errors.size)
    }
}
