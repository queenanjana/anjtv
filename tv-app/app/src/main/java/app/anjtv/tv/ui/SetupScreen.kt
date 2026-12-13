package app.anjtv.tv.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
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
import androidx.compose.ui.focus.focusProperties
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
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import androidx.tv.material3.Button
import androidx.tv.material3.MaterialTheme
import androidx.tv.material3.Text

private val CableBlue = Color(0xFF1B2A8C)
private val Gold = Color(0xFFFFC400)

/**
 * First run (REQ-016): accept or change the backend address (filled in from the build), then show
 * the code to approve in the console beside a sign-in with email and emailed code (REQ-034), or
 * "Send me a new code" with just the email (REQ-036).
 */
@Composable
fun SetupScreen(
    state: Screen.Setup,
    onSubmit: (String) -> Unit,
    onSignIn: (email: String, code: String) -> Unit,
    onNewCode: (email: String) -> Unit,
) {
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
            Row(horizontalArrangement = Arrangement.spacedBy(64.dp), verticalAlignment = Alignment.Top) {
                Column(horizontalAlignment = Alignment.CenterHorizontally) { PairingCode(code, state.backendUrl) }
                Column(verticalArrangement = Arrangement.spacedBy(12.dp)) { InviteSignIn(onSignIn, onNewCode) }
            }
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

/**
 * Email, then code, then "Sign in" and "Send me a new code". Enter or Down on a field moves on and
 * Up moves back, so a remote (and the adb test driver) walks it the same way every time.
 */
@Composable
private fun InviteSignIn(onSignIn: (String, String) -> Unit, onNewCode: (String) -> Unit) {
    var email by remember { mutableStateOf("") }
    var code by remember { mutableStateOf("") }
    val emailFocus = remember { FocusRequester() }
    val codeFocus = remember { FocusRequester() }
    val signInFocus = remember { FocusRequester() }
    val newCodeFocus = remember { FocusRequester() }
    Text("Or sign in with your invite", color = Color.White, style = MaterialTheme.typography.titleLarge)
    SetupField(email, { email = it.take(EMAIL_FIELD_MAX) }, "Email", "InviteEmail", KeyboardOptions(
        autoCorrectEnabled = false, keyboardType = KeyboardType.Email, imeAction = ImeAction.Next),
        Modifier.focusRequester(emailFocus), onEnter = { codeFocus.requestFocus() }, onDown = { codeFocus.requestFocus() },
        onUp = {})
    SetupField(code, { code = it.take(INVITE_FIELD_MAX) }, "Code", "InviteCode", KeyboardOptions(
        capitalization = KeyboardCapitalization.Characters, autoCorrectEnabled = false,
        keyboardType = KeyboardType.Ascii, imeAction = ImeAction.Go),
        Modifier.focusRequester(codeFocus), letterSpacing = 8.sp,
        onEnter = { onSignIn(email, code) }, onDown = { signInFocus.requestFocus() }, onUp = { emailFocus.requestFocus() })
    Row(horizontalArrangement = Arrangement.spacedBy(16.dp)) {
        Button(onClick = { onSignIn(email, code) }, modifier = Modifier.focusRequester(signInFocus)
            .focusProperties { right = newCodeFocus; up = codeFocus }.testTag("SignIn")) { Text("Sign in") }
        Button(onClick = { onNewCode(email) }, modifier = Modifier.focusRequester(newCodeFocus)
            .focusProperties { left = signInFocus; up = codeFocus }.testTag("SendNewCode")) { Text("Send me a new code") }
    }
    Text("The email your invite went to, and the 6-character code in it", color = Color.LightGray)
    LaunchedEffect(Unit) { emailFocus.requestFocus() }
}

@Composable
private fun SetupField(
    value: String,
    onChange: (String) -> Unit,
    label: String,
    tag: String,
    keyboard: KeyboardOptions,
    modifier: Modifier,
    letterSpacing: TextUnit = TextUnit.Unspecified,
    onEnter: () -> Unit,
    onDown: () -> Unit,
    onUp: () -> Unit,
) {
    Text(label, color = Color.LightGray)
    BasicTextField(
        value = value,
        onValueChange = onChange,
        singleLine = true,
        textStyle = TextStyle(color = Gold, fontSize = 28.sp, letterSpacing = letterSpacing),
        cursorBrush = SolidColor(Gold),
        keyboardOptions = keyboard,
        keyboardActions = KeyboardActions(onNext = { onEnter() }, onGo = { onEnter() }),
        modifier = modifier
            .width(520.dp)
            .background(Color(0x33FFFFFF))
            .padding(12.dp)
            .testTag(tag)
            .onPreviewKeyEvent {
                val enter = it.key == Key.Enter || it.key == Key.NumPadEnter
                val down = it.key == Key.DirectionDown
                val up = it.key == Key.DirectionUp
                if (it.type == KeyEventType.KeyUp) {
                    if (enter) onEnter()
                    if (down) onDown()
                    if (up) onUp()
                }
                enter || down || up
            },
    )
}

private const val INVITE_FIELD_MAX = 12 // room for spaces or a dash between the 6 characters
private const val EMAIL_FIELD_MAX = 254
