package app.anjtv.tv.data

import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

/** The client endpoints of the anjtv backend (REQ-012, REQ-013, REQ-014, REQ-021, REQ-034). */
interface AnjtvApi {
    @POST("v1/device-pairings")
    suspend fun startPairing(): Pairing

    @GET("v1/device-pairings/{pairing_id}")
    suspend fun pairing(@Path("pairing_id") pairingId: String): Pairing

    @POST("v1/invite-redemptions")
    suspend fun redeemInvite(@Body request: InviteRedemptionRequest): InviteRedemption

    @GET("v1/channels")
    suspend fun channels(): ChannelList

    @GET("v1/channels/{channel_number}/now-playing")
    suspend fun nowPlaying(@Path("channel_number") channelNumber: Int): NowPlaying

    @GET("v1/guide")
    suspend fun guide(@Query("start_time") startTime: String, @Query("hours") hours: Int): Guide
}
