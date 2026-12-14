package app.anjtv.tv.data

import android.content.Context
import androidx.datastore.preferences.core.Preferences
import androidx.datastore.preferences.core.booleanPreferencesKey
import androidx.datastore.preferences.core.edit
import androidx.datastore.preferences.core.intPreferencesKey
import androidx.datastore.preferences.core.stringPreferencesKey
import androidx.datastore.preferences.preferencesDataStore
import kotlinx.coroutines.flow.first

private val Context.dataStore by preferencesDataStore(name = "anjtv")

/**
 * What the app remembers: backend, device (token encrypted, REQ-016), last channel (REQ-017) and
 * whether subtitles are on (REQ-042).
 */
data class SavedPairing(val backendUrl: String, val deviceId: String, val token: String)

class Settings(private val context: Context, private val cipher: TokenCipher = TokenCipher()) {
    private object Keys {
        val backendUrl = stringPreferencesKey("backend_url")
        val deviceId = stringPreferencesKey("device_id")
        val encryptedToken = stringPreferencesKey("device_token_encrypted")
        val lastChannel = intPreferencesKey("last_channel")
        val subtitlesEnabled = booleanPreferencesKey("subtitles_enabled")
    }

    private suspend fun prefs(): Preferences = context.dataStore.data.first()

    suspend fun pairing(): SavedPairing? {
        val prefs = prefs()
        val url = prefs[Keys.backendUrl] ?: return null
        val deviceId = prefs[Keys.deviceId] ?: return null
        val token = prefs[Keys.encryptedToken]?.let(cipher::decrypt) ?: return null
        return SavedPairing(url, deviceId, token)
    }

    suspend fun savePairing(backendUrl: String, deviceId: String, token: String) {
        val encrypted = cipher.encrypt(token)
        context.dataStore.edit {
            it[Keys.backendUrl] = backendUrl
            it[Keys.deviceId] = deviceId
            it[Keys.encryptedToken] = encrypted
        }
    }

    /** The device was revoked: forget the token and the key, keep the backend address to re-pair. */
    suspend fun forgetPairing() {
        context.dataStore.edit {
            it.remove(Keys.deviceId)
            it.remove(Keys.encryptedToken)
        }
        cipher.forget()
    }

    suspend fun backendUrl(): String? = prefs()[Keys.backendUrl]

    suspend fun lastChannel(): Int? = prefs()[Keys.lastChannel]

    suspend fun saveLastChannel(number: Int) {
        context.dataStore.edit { it[Keys.lastChannel] = number }
    }

    /** A newly set-up TV starts with subtitles off. */
    suspend fun subtitlesEnabled(): Boolean = prefs()[Keys.subtitlesEnabled] ?: false

    suspend fun saveSubtitlesEnabled(on: Boolean) {
        context.dataStore.edit { it[Keys.subtitlesEnabled] = on }
    }
}
