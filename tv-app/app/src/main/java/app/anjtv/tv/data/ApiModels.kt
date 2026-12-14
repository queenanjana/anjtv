package app.anjtv.tv.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// Responses of the anjtv /v1 API (REQ-012, REQ-014, REQ-021). Required fields are non-null, so a
// response missing one fails to parse instead of reaching the UI half-filled.

@Serializable
data class InviteRedemptionRequest(
    val email: String,
    @SerialName("invite_code") val inviteCode: String,
)

/** Asks for a new code by email (REQ-036); the answer is the same whether or not it is registered. */
@Serializable
data class CodeRequest(val email: String)

@Serializable
data class CodeRequestAnswer(val detail: String? = null, val email: String? = null)

/** The signed-in TV's user (REQ-037). */
@Serializable
data class Me(@SerialName("user_id") val userId: Int, val email: String)

@Serializable
data class MyDevice(
    @SerialName("device_id") val deviceId: String,
    @SerialName("device_name") val deviceName: String,
    @SerialName("created_at") val createdAt: String,
    @SerialName("last_seen_at") val lastSeenAt: String? = null,
    @SerialName("is_this_device") val isThisDevice: Boolean = false,
)

@Serializable
data class MyDevices(val devices: List<MyDevice>)

/** A redeemed invite code (REQ-034): the new device and its token, given once. */
@Serializable
data class InviteRedemption(
    @SerialName("device_id") val deviceId: String,
    @SerialName("device_token") val deviceToken: String,
)

@Serializable
data class Pairing(
    @SerialName("pairing_id") val pairingId: String,
    @SerialName("pairing_code") val pairingCode: String,
    @SerialName("expires_at") val expiresAt: String,
    val status: String,
    @SerialName("device_id") val deviceId: String? = null,
    @SerialName("device_token") val deviceToken: String? = null,
)

@Serializable
data class Channel(
    @SerialName("channel_number") val number: Int,
    val name: String,
    @SerialName("is_on_air") val isOnAir: Boolean,
)

@Serializable
data class ChannelList(val channels: List<Channel>)

@Serializable
data class Segment(
    val kind: String,
    @SerialName("media_url") val mediaUrl: String,
    @SerialName("offset_ms") val offsetMs: Long,
    @SerialName("duration_ms") val durationMs: Long,
    @SerialName("segment_start_time") val startTime: String,
    @SerialName("segment_end_time") val endTime: String,
    @SerialName("program_title") val programTitle: String,
    /** English subtitles from Plex for this segment's file (REQ-041); older backends send none. */
    val subtitles: List<SubtitleRef> = emptyList(),
)

/** One subtitle the backend serves at [url] (`/v1/subtitles/{id}`), in [format] `srt`, `vtt` or `ass`. */
@Serializable
data class SubtitleRef(val language: String, val format: String, val url: String)

@Serializable
data class Program(
    val title: String,
    @SerialName("start_time") val startTime: String,
    @SerialName("end_time") val endTime: String,
)

@Serializable
data class NowPlaying(
    @SerialName("channel_number") val channelNumber: Int,
    val segment: Segment,
    val program: Program,
    val upcoming: List<Segment>,
)

// GET /v1/guide (REQ-013): programs per channel, commercial breaks folded in.
@Serializable
data class GuideProgram(
    val title: String,
    @SerialName("show_title") val showTitle: String? = null,
    @SerialName("season_number") val seasonNumber: Int? = null,
    @SerialName("episode_number") val episodeNumber: Int? = null,
    val year: Int? = null,
    val summary: String? = null,
    @SerialName("start_time") val startTime: String,
    @SerialName("end_time") val endTime: String,
)

@Serializable
data class GuideChannel(
    @SerialName("channel_number") val number: Int,
    val name: String,
    @SerialName("is_on_air") val isOnAir: Boolean,
    val programs: List<GuideProgram>,
)

@Serializable
data class Guide(
    @SerialName("start_time") val startTime: String,
    @SerialName("end_time") val endTime: String,
    val channels: List<GuideChannel>,
)
