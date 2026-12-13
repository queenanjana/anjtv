package app.anjtv.tv.live

import app.anjtv.tv.live.AudioState.Candidate
import org.junit.Assert.assertEquals
import org.junit.Test

// REQ-030 (SPEC-002): the debug state names the segment's audio and whether it can be decoded.
class LivePlayerAudioStateTest {
    @Test
    fun selectedTrackIsReported() {
        val state = AudioState.of(listOf(
            Candidate("audio/eac3", supported = true, selected = false),
            Candidate("audio/ac3", supported = true, selected = true),
        ))
        assertEquals(AudioState("audio/ac3", true), state)
    }

    @Test
    fun undecodableAudioIsReportedUnsupported() {
        // No renderer can decode it, so nothing is selected: report the first track as unsupported.
        val state = AudioState.of(listOf(Candidate("audio/vnd.dts.hd", supported = false, selected = false)))
        assertEquals(AudioState("audio/vnd.dts.hd", false), state)
    }

    @Test
    fun fileWithoutAudioIsNotAnError() {
        assertEquals(AudioState(AudioState.NONE, true), AudioState.of(emptyList()))
    }

    @Test
    fun missingMimeTypeIsNone() {
        assertEquals(AudioState(AudioState.NONE, true), AudioState.of(listOf(Candidate(null, true, true))))
    }
}
