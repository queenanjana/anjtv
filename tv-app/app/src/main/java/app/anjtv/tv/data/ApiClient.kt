package app.anjtv.tv.data

import java.util.concurrent.TimeUnit
import kotlinx.serialization.json.Json
import okhttp3.Interceptor
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import retrofit2.HttpException
import retrofit2.Retrofit
import retrofit2.converter.kotlinx.serialization.asConverterFactory

private val json = Json { ignoreUnknownKeys = true }

/**
 * Shared HTTP client: timeouts on every call, and the device token on every request (REQ-004).
 * With a [clock], every response also tells it the backend's time (REQ-017). Plex subtitles that
 * fail to load come back empty ([SubtitleFallback], REQ-041).
 */
fun httpClient(clock: ServerClock? = null, token: () -> String?): OkHttpClient =
    OkHttpClient.Builder()
        .connectTimeout(5, TimeUnit.SECONDS)
        .readTimeout(15, TimeUnit.SECONDS)
        .addInterceptor(SubtitleFallback) // outermost, so it also sees network failures
        .addInterceptor(Interceptor { chain ->
            val request = chain.request()
            val bearer = token()
            chain.proceed(
                if (bearer == null) request
                else request.newBuilder().header("Authorization", "Bearer $bearer").build()
            )
        })
        .apply { clock?.let { addInterceptor(it.interceptor) } }
        .build()

fun anjtvApi(backendUrl: String, client: OkHttpClient): AnjtvApi =
    Retrofit.Builder()
        .baseUrl(backendUrl)
        .client(client)
        .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
        .build()
        .create(AnjtvApi::class.java)

/** True when the backend refused the device token: it was revoked, so the app returns to Setup (REQ-016). */
fun Throwable.isUnauthorized(): Boolean = this is HttpException && code() == 401

/**
 * Turns what the viewer typed (LAN IP, host name, or a full URL) into the backend's base URL.
 * Bare addresses get http:// and the default port 4242; tailnet names keep the https:// they're given.
 */
fun normalizeBackendUrl(input: String): String? {
    val text = input.trim().trimEnd('/')
    if (text.isEmpty() || text.any { it.isWhitespace() }) return null
    val withScheme = if ("://" in text) text else "http://$text"
    val scheme = withScheme.substringBefore("://")
    if (scheme != "http" && scheme != "https") return null
    val authority = withScheme.substringAfter("://").substringBefore('/')
    if (authority.isEmpty()) return null
    val path = withScheme.substringAfter("://").removePrefix(authority)
    val hasPort = authority.substringAfterLast(']').contains(':')
    val port = if (hasPort || scheme == "https") "" else ":4242"
    return "$scheme://$authority$port$path/"
}
