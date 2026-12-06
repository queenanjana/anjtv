package app.anjtv.tv.live

import android.content.Context
import androidx.annotation.OptIn
import androidx.media3.common.MediaItem
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.HttpDataSource
import androidx.media3.datasource.okhttp.OkHttpDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import app.anjtv.tv.DebugState
import app.anjtv.tv.data.Segment
import okhttp3.OkHttpClient

/**
 * Media3 player for one channel's clips (REQ-017). It reports the playing segment and whether
 * the queue is running low, and passes failures on (401 → Setup, others → No Signal).
 */
@OptIn(UnstableApi::class)
class LivePlayer(
    context: Context,
    client: OkHttpClient,
    private val onSegment: (Segment) -> Unit,
    private val onRunningLow: () -> Unit,
    private val onFailure: (unauthorized: Boolean) -> Unit,
) {
    val player: ExoPlayer = ExoPlayer.Builder(context)
        .setMediaSourceFactory(DefaultMediaSourceFactory(OkHttpDataSource.Factory(client)))
        .build()
    private val clips = mutableMapOf<String, Clip>()

    init {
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

            override fun onPlayerError(error: PlaybackException) {
                val status = (error.cause as? HttpDataSource.InvalidResponseCodeException)?.responseCode
                onFailure(status == 401)
            }
        })
    }

    val queuedKeys: List<String> get() = (0 until player.mediaItemCount).map { player.getMediaItemAt(it).mediaId }

    /** Replace the queue and start playing from the live position. */
    fun tune(fresh: List<Clip>) {
        clips.clear()
        player.setMediaItems(fresh.map(::item))
        player.prepare()
        player.play()
    }

    fun append(fresh: List<Clip>) = player.addMediaItems(fresh.map(::item))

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
            .setClippingConfiguration(
                MediaItem.ClippingConfiguration.Builder()
                    .setStartPositionMs(clip.startMs)
                    .setEndPositionMs(clip.endMs)
                    .build()
            )
            .build()
    }

    companion object {
        private const val LOW_WATER = 3

        /** Playing, or rebuffering with play still on; stopped, ended and failed players are not. */
        fun isPlaying(playWhenReady: Boolean, state: Int): Boolean =
            playWhenReady && (state == Player.STATE_READY || state == Player.STATE_BUFFERING)
    }
}
