package app.anjtv.tv.live

import androidx.media3.exoplayer.DefaultRenderersFactory
import org.junit.Assert.assertEquals
import org.junit.Test

// REQ-030 (SPEC-002): Dolby audio falls back to FFmpeg only when the box has no decoder of its own.
class LivePlayerAudioTest {
    @Test
    fun boxDecodersComeBeforeFfmpeg() {
        // ON adds extension renderers after the MediaCodec ones; PREFER would put FFmpeg first and
        // stop boxes from passing Dolby through to the TV or receiver.
        assertEquals(DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON, LivePlayer.EXTENSION_RENDERER_MODE)
    }

    @Test
    fun ffmpegAudioRendererIsBundled() {
        // DefaultRenderersFactory finds the renderer by reflection and silently skips it when it's
        // missing, which would bring back the silent Dolby episodes.
        Class.forName("androidx.media3.decoder.ffmpeg.FfmpegAudioRenderer")
    }
}
