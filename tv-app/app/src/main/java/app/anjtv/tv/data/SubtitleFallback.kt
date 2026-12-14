package app.anjtv.tv.data

import java.io.IOException
import okhttp3.Interceptor
import okhttp3.Protocol
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody

/**
 * A Plex subtitle that can't be fetched (Plex down: 502, or no network) becomes an empty one, so
 * the player keeps playing video and audio without subtitles instead of failing the channel (REQ-041).
 */
object SubtitleFallback : Interceptor {
    const val PATH_PREFIX = "/v1/subtitles/"

    override fun intercept(chain: Interceptor.Chain): Response {
        val request = chain.request()
        if (!request.url.encodedPath.startsWith(PATH_PREFIX)) return chain.proceed(request)
        val response = try {
            chain.proceed(request)
        } catch (error: IOException) {
            return empty(chain)
        }
        if (response.isSuccessful) return response
        response.close()
        return empty(chain)
    }

    private fun empty(chain: Interceptor.Chain): Response = Response.Builder()
        .request(chain.request())
        .protocol(Protocol.HTTP_1_1)
        .code(200)
        .message("OK")
        .body(ByteArray(0).toResponseBody(null))
        .build()
}
