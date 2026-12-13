package app.anjtv.tv.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.Text

private val CableBlue = Color(0xFF1B2A8C)
private val Gold = Color(0xFFFFC400)

/**
 * First run (REQ-016): accept or change the backend address (filled in from the build), then show
 * the code to approve in the console, or take an emailed invite code instead (REQ-034).
 */
@Composable
fun SetupScreen(state: Screen.Setup, onSubmit: (String) -> Unit, onInviteCode: (String) -> Unit) {
    Column(
        Modifier.fillMaxSize().background(CableBlue).padding(48.dp).testTag(Screens.SETUP),
        verticalArrangement = Arrangement.spacedBy(24.dp, Alignment.CenterVertically),
        horizontalAlignment = Alignment.CenterHorizontally,
    ) {
        Text("anjtv", color = Gold, style = MaterialTheme.typography.displayMedium)
        val code = state.pairingCode
        if (code == null) {
            AddressEntry(state.backendUrl, onSubmit)
        } else {
            PairingCode(code, state.backendUrl)
            InviteCodeEntry(onInviteCode)
        }
        state.message?.let { Text(it, color = Color.White, style = MaterialTheme.typography.bodyLarge) }
    }
}

@Composable
private fun AddressEntry(initial: String, onSubmit: (String) -> Unit) {
    var text by remember(initial) { mutableStateOf(initial) }
    val focus = remember { FocusRequester() }
    Text("Server address", color = Color.White, style = MaterialTheme.typography.titleLarge)
    BasicTextField(
        value = text,
        onValueChange = { text = it },
        singleLine = true,
        textStyle = TextStyle(color = Color.White, fontSize = 32.sp),
        cursorBrush = SolidColor(Gold),
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri, imeAction = ImeAction.Go),
        keyboardActions = KeyboardActions(onGo = { onSubmit(text) }),
        modifier = Modifier
            .width(640.dp)
            .background(Color(0x33FFFFFF))
            .padding(16.dp)
            .focusRequester(focus)
            .testTag("BackendAddress")
            .onPreviewKeyEvent {
                val enter = it.key == Key.Enter || it.key == Key.NumPadEnter
                if (enter && it.type == KeyEventType.KeyUp) onSubmit(text)
                enter
            },
    )
    Text("e.g. 192.168.1.20 or https://anjtv.your-tailnet.ts.net", color = Color.LightGray)
    LaunchedEffect(Unit) { focus.requestFocus() }
}

@Composable
private fun PairingCode(code: String, backendUrl: String) {
    Text("Approve this TV in the anjtv console", color = Color.White, style = MaterialTheme.typography.titleLarge)
    Text(code, color = Gold, fontSize = 96.sp, letterSpacing = 16.sp, modifier = Modifier.testTag("PairingCode"))
    Text("${backendUrl}admin/devices", color = Color.LightGray, style = MaterialTheme.typography.bodyLarge)
}

@Composable
private fun InviteCodeEntry(onSubmit: (String) -> Unit) {
    var text by remember { mutableStateOf("") }
    val focus = remember { FocusRequester() }
    Text("Or enter invite code", color = Color.White, style = MaterialTheme.typography.titleLarge)
    BasicTextField(
        value = text,
        onValueChange = { text = it.take(INVITE_FIELD_MAX) },
        singleLine = true,
        textStyle = TextStyle(color = Gold, fontSize = 48.sp, letterSpacing = 12.sp),
        cursorBrush = SolidColor(Gold),
        keyboardOptions = KeyboardOptions(
            capitalization = KeyboardCapitalization.Characters,
            autoCorrectEnabled = false,
            keyboardType = KeyboardType.Ascii,
            imeAction = ImeAction.Go,
        ),
        keyboardActions = KeyboardActions(onGo = { onSubmit(text) }),
        modifier = Modifier
            .width(420.dp)
            .background(Color(0x33FFFFFF))
            .padding(16.dp)
            .focusRequester(focus)
            .testTag("InviteCode")
            .onPreviewKeyEvent {
                val enter = it.key == Key.Enter || it.key == Key.NumPadEnter
                if (enter && it.type == KeyEventType.KeyUp) onSubmit(text)
                enter
            },
    )
    Text("The 6-character code from your invite email", color = Color.LightGray)
    LaunchedEffect(Unit) { focus.requestFocus() }
}

private const val INVITE_FIELD_MAX = 12 // room for spaces or a dash between the 6 characters
