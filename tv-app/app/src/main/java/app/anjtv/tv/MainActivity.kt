package app.anjtv.tv

import android.content.pm.ApplicationInfo
import android.os.Bundle
import android.view.KeyEvent
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.lifecycle.lifecycleScope
import app.anjtv.tv.data.Settings
import app.anjtv.tv.ui.AnjtvApp
import app.anjtv.tv.ui.AppController
import java.io.FileDescriptor
import java.io.PrintWriter

class MainActivity : ComponentActivity() {
    private lateinit var controller: AppController

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        controller = AppController(applicationContext, Settings(applicationContext), lifecycleScope)
        setContent { AnjtvApp(controller) }
        controller.start()
    }

    /**
     * The remote's Guide key (REQ-019), when it reaches the activity without a Compose handler taking
     * it (some Google TV builds deliver KEYCODE_GUIDE that way). Menu and OK open the Guide too.
     */
    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        if (keyCode == KeyEvent.KEYCODE_GUIDE && controller.toggleGuide()) return true
        return super.onKeyDown(keyCode, event)
    }

    override fun onDestroy() {
        controller.release()
        super.onDestroy()
    }

    override fun dump(prefix: String, fd: FileDescriptor?, writer: PrintWriter, args: Array<out String>?) {
        super.dump(prefix, fd, writer, args)
        DebugState.dump(writer, (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0)
    }
}
