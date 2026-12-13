package app.anjtv.tv.data

import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.DELETE
import retrofit2.http.GET
import retrofit2.http.POST
import retrofit2.http.Path
import retrofit2.http.Query

/** The client endpoints of the anjtv backend (REQ-012, REQ-013, REQ-014, REQ-021, REQ-034, REQ-036, REQ-037). */
interface AnjtvApi {
    @POST("v1/device-pairings")
    suspend fun startPairing(): Pairing

    @GET("v1/device-pairings/{pairing_id}")
    suspend fun pairing(@Path("pairing_id") pairingId: String): Pairing

    @POST("v1/invite-redemptions")
    suspend fun redeemInvite(@Body request: InviteRedemptionRequest): InviteRedemption

    @POST("v1/code-requests")
    suspend fun requestCode(@Body request: CodeRequest): CodeRequestAnswer

    @GET("v1/me")
    suspend fun me(): Me

    @GET("v1/me/devices")
    suspend fun myDevices(): MyDevices

    @DELETE("v1/me/devices/{device_id}")
    suspend fun unpair(@Path("device_id") deviceId: String): Response<Unit>

    @POST("v1/me/code-requests")
    suspend fun requestMyCode(): CodeRequestAnswer

    @GET("v1/channels")
    suspend fun channels(): ChannelList

    @GET("v1/channels/{channel_number}/now-playing")
    suspend fun nowPlaying(@Path("channel_number") channelNumber: Int): NowPlaying

    @GET("v1/guide")
    suspend fun guide(@Query("start_time") startTime: String, @Query("hours") hours: Int): Guide
}
