package app.anjtv.tv

import android.content.pm.ApplicationInfo
import android.os.Bundle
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

    override fun onDestroy() {
        controller.release()
        super.onDestroy()
    }

    override fun dump(prefix: String, fd: FileDescriptor?, writer: PrintWriter, args: Array<out String>?) {
        super.dump(prefix, fd, writer, args)
        DebugState.dump(writer, (applicationInfo.flags and ApplicationInfo.FLAG_DEBUGGABLE) != 0)
    }
}
