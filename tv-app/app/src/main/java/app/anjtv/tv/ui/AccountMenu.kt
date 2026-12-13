package app.anjtv.tv.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Text
import app.anjtv.tv.account.AccountController
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import java.time.format.FormatStyle

private val NAVY = Color(0xF20A0F3C)
private val ROW_BLUE = Color(0xFF1B2A8C)
private val GOLD = Color(0xFFFFC400)

/** "My anjtv" (REQ-037): Account (email) and My TVs (Unpair), with a code for another TV. */
@Composable
fun AccountMenu(account: AccountController) {
    val focused = account.items.getOrNull(account.focus)
    Column(
        Modifier.fillMaxSize().background(NAVY).padding(horizontal = 96.dp, vertical = 48.dp).testTag(Screens.ACCOUNT_MENU),
        verticalArrangement = Arrangement.spacedBy(12.dp),
    ) {
        Text("MY ANJTV", color = GOLD, fontSize = 32.sp, fontWeight = FontWeight.Bold)
        Text("Account", color = GOLD, fontSize = 22.sp)
        Text(account.email ?: "", color = Color.White, fontSize = 26.sp)
        Text("My TVs", color = GOLD, fontSize = 22.sp, modifier = Modifier.padding(top = 16.dp))
        MenuItem("Send me a code for another TV", focused == AccountController.SEND_CODE)
        account.devices.forEach { device ->
            val seen = device.lastSeenAt?.let { "last seen ${localTime(it)}" } ?: "not seen yet"
            val label = "${device.deviceName}${if (device.isThisDevice) "  (This TV)" else ""}  ·  $seen  ·  Unpair"
            MenuItem(label, focused == AccountController.UNPAIR + device.deviceId)
        }
        account.message?.let { Text(it, color = Color.White, fontSize = 22.sp, modifier = Modifier.padding(top = 16.dp)) }
        Text("Up/Down to choose · OK to select · Back to close", color = Color.LightGray, fontSize = 16.sp)
    }
}

@Composable
private fun MenuItem(label: String, focused: Boolean) {
    Box(Modifier.width(820.dp).background(if (focused) GOLD else ROW_BLUE)
        .border(if (focused) 3.dp else 0.dp, Color.White).padding(horizontal = 16.dp, vertical = 10.dp)) {
        Text(label, color = if (focused) Color.Black else Color.White, fontSize = 20.sp, maxLines = 1)
    }
}

private fun localTime(stamp: String): String =
    runCatching {
        DateTimeFormatter.ofLocalizedDateTime(FormatStyle.SHORT).withZone(ZoneId.systemDefault()).format(Instant.parse(stamp))
    }.getOrDefault(stamp)
