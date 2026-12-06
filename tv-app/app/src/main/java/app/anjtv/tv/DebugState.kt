package app.anjtv.tv

import java.io.PrintWriter
import java.util.concurrent.ConcurrentHashMap

/**
 * What the app is showing, for the adb acceptance driver (`adb shell dumpsys activity`).
 * Secrets (`debug_token`) are printed only by debuggable builds; the release build prints none.
 */
object DebugState {
    private val values = ConcurrentHashMap<String, String>()
    private val secrets = setOf("debug_token")

    operator fun set(key: String, value: String?) {
        if (value == null) values.remove(key) else values[key] = value
    }

    fun dump(writer: PrintWriter, debuggable: Boolean) {
        values.toSortedMap().forEach { (key, value) ->
            if (debuggable || key !in secrets) writer.println("anjtv.$key=$value")
        }
    }
}
