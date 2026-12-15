package app.anjtv.tv.live

import android.content.Context
import android.net.Uri
import android.util.Log
import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MimeTypes
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.Tracks
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.HttpDataSource
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.decoder.ffmpeg.FfmpegLibrary
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import app.anjtv.tv.DebugState
import app.anjtv.tv.data.Segment
import okhttp3.OkHttpClient

/**
 * Media3 player for one channel's clips (REQ-017). It reports the playing segment and whether
 * the queue is running low, and passes failures on (401 → Setup, others → No Signal).
 * English audio plays first (REQ-040) and English subtitles show when on (REQ-041), by [TrackPreferences].
 */
@OptIn(UnstableApi::class)
class LivePlayer(
    context: Context,
    client: OkHttpClient,
    private val onSegment: (Segment) -> Unit,
    private val onRunningLow: () -> Unit,
    private val onFailure: (unauthorized: Boolean) -> Unit,
) {
    // The FFmpeg extension decodes AC3, E-AC3 and DTS when the box can't (REQ-030). Mode ON puts it
    // after the box's own decoders, so boxes that decode or pass through Dolby keep doing that.
    val player: ExoPlayer = ExoPlayer.Builder(
        context,
        DefaultRenderersFactory(context).setExtensionRendererMode(EXTENSION_RENDERER_MODE),
    )
        .setMediaSourceFactory(DefaultMediaSourceFactory(OkHttpDataSource.Factory(client)))
        .build()
    private val clips = mutableMapOf<String, Clip>()

    init {
        DebugState["ffmpeg_audio_decoders"] = ffmpegAudioDecoders()
        setSubtitles(false)
        DebugState["subtitle_language"] = TrackPreferences.NONE
        player.addListener(object : Player.Listener {
            override fun onMediaItemTransition(item: MediaItem?, reason: Int) {
                item?.let { clips[it.mediaId] }?.let { onSegment(it.segment) }
                val left = player.mediaItemCount - player.currentMediaItemIndex - 1
                if (left <= LOW_WATER) onRunningLow()
                // Drop played clips so a TV left on one channel for days keeps a short queue.
                val played = player.currentMediaItemIndex
                if (played > 0) {
                    (0 until played).forEach { clips.remove(player.getMediaItemAt(it).mediaId) }
                    player.removeMediaItems(0, played)
                }
            }

            // A handoff between queued clips rebuffers briefly; the channel is still playing (REQ-017).
            override fun onEvents(player: Player, events: Player.Events) {
                DebugState["playing"] = isPlaying(player.playWhenReady, player.playbackState).toString()
            }

            override fun onTracksChanged(tracks: Tracks) {
                val audio = AudioState.of(AudioState.candidates(tracks))
                DebugState["audio_format"] = audio.format
                DebugState["audio_supported"] = audio.supported.toString()
                if (!audio.supported) Log.w(TAG, "no decoder for audio ${audio.format}; playing video only")
                DebugState["audio_language"] = TrackPreferences.selectedLanguage(
                    TrackPreferences.choices(tracks, C.TRACK_TYPE_AUDIO)) ?: TrackPreferences.UNDETERMINED
                DebugState["subtitle_language"] = TrackPreferences.selectedLanguage(
                    TrackPreferences.choices(tracks, C.TRACK_TYPE_TEXT)) ?: TrackPreferences.NONE
            }

            override fun onPlayerError(error: PlaybackException) {
                val status = (error.cause as? HttpDataSource.InvalidResponseCodeException)?.responseCode
                onFailure(status == 401)
            }
        })
    }

    /** Subtitles on or off (REQ-041, REQ-042); applies to what plays now and every later clip. */
    fun setSubtitles(on: Boolean) {
        player.trackSelectionParameters = TrackPreferences.parameters(player.trackSelectionParameters, on)
        DebugState["subtitles_enabled"] = on.toString()
    }

    /** Queued clips from the one playing now on. */
    val queuedClips: List<Clip>
        get() = (player.currentMediaItemIndex until player.mediaItemCount)
            .mapNotNull { clips[player.getMediaItemAt(it).mediaId] }

    /** Replace the queue and start playing from the live position. */
    fun tune(fresh: List<Clip>) {
        clips.clear()
        player.setMediaItems(fresh.map(::item))
        player.prepare()
        player.play()
    }

    /** Brings the queue in line with a refreshed schedule, so moved breaks play where they now are (REQ-017). */
    fun apply(change: QueueChange) {
        when (change) {
            QueueChange.None -> Unit
            is QueueChange.Retune -> tune(change.clips)
            is QueueChange.Replace -> {
                val from = player.currentMediaItemIndex + change.from
                if (from < player.mediaItemCount) {
                    (from until player.mediaItemCount).forEach { clips.remove(player.getMediaItemAt(it).mediaId) }
                    player.removeMediaItems(from, player.mediaItemCount)
                }
                player.addMediaItems(change.clips.map(::item))
            }
        }
    }

    /** Position in the file that is playing now, for the debug state (REQ-017 acceptance test). */
    fun filePositionMs(): Long? {
        val clip = player.currentMediaItem?.mediaId?.let { clips[it] } ?: return null
        return clip.startMs + player.currentPosition
    }

    fun currentClip(): Clip? = player.currentMediaItem?.mediaId?.let { clips[it] }

    fun release() = player.release()

    private fun item(clip: Clip): MediaItem {
        clips[clip.key] = clip
        return MediaItem.Builder()
            .setMediaId(clip.key)
            .setUri(clip.url)
            .setSubtitleConfigurations(clip.subtitles.map(::subtitle))
            .setClippingConfiguration(
                MediaItem.ClippingConfiguration.Builder()
                    .setStartPositionMs(clip.startMs)
                    .setEndPositionMs(clip.endMs)
                    .build()
            )
            .build()
    }

    /** A Plex subtitle beside the file; the clipping on the item applies to it too, so cues stay in step. */
    private fun subtitle(side: SideSubtitle): MediaItem.SubtitleConfiguration =
        MediaItem.SubtitleConfiguration.Builder(Uri.parse(side.url))
            .setMimeType(side.mimeType)
            .setLanguage(side.language)
            .build()

    companion object {
        private const val TAG = "LivePlayer"
        private const val LOW_WATER = 3
        const val EXTENSION_RENDERER_MODE = DefaultRenderersFactory.EXTENSION_RENDERER_MODE_ON

        /** Software audio decoders this build carries, by FFmpeg name (`ac3,eac3,dca`), for REQ-030. */
        private val FFMPEG_AUDIO = linkedMapOf(
            MimeTypes.AUDIO_AC3 to "ac3",
            MimeTypes.AUDIO_E_AC3 to "eac3",
            MimeTypes.AUDIO_DTS to "dca",
        )

        fun ffmpegAudioDecoders(): String =
            if (!FfmpegLibrary.isAvailable()) AudioState.NONE
            else FFMPEG_AUDIO.filterKeys(FfmpegLibrary::supportsFormat).values.joinToString(",")

        /** Playing, or rebuffering with play still on; stopped, ended and failed players are not. */
        fun isPlaying(playWhenReady: Boolean, state: Int): Boolean =
            playWhenReady && (state == Player.STATE_READY || state == Player.STATE_BUFFERING)
    }
}
