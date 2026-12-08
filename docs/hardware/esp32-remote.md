# ESP32 90s-style remote (BLE HID)

A gutted old cable-box remote, rewired to an ESP32-S3 that pairs with the Onn Google TV box as a Bluetooth LE keyboard and consumer-control device, to drive the AnjTV app.

Status: build plan only. No firmware is in this repository yet.

## 1. Board choice

- **Pick: Seeed XIAO ESP32-S3.** It is tiny (21 × 17.5 mm), so it fits inside a remote shell. It has a built-in LiPo charger (USB-C), battery pads, and about 14 µA in deep sleep.
- Why not the others:
  - **ESP32-C3:** it can only wake from deep sleep on GPIO0–5, which is too few pins for a key matrix.
  - **Original ESP32:** its ext1 wake can't do "any pin low", and it has no built-in charger on most boards.
  - **XIAO nRF52840:** this is the better choice if wake lag bothers you (see §6). It stays connected at a few µA, so there is no reconnect delay. It uses a different toolchain (Adafruit Bluefruit), but the same key map.
- **Pin budget:** the XIAO has 11 usable pins, which gives at most **10 matrix lines** (for example 5 × 5 = 25 keys) plus 1 for battery sense. If the remote's matrix needs more than 10 lines to reach the keys in §4, use a LOLIN S3 Mini (27 GPIO) with a TP4056 charger board instead.

## 2. Parts list (rough prices, USD, 2026; check before buying)

| Part | Qty | ~Price |
|---|---|---|
| Seeed XIAO ESP32-S3 | 1 | $7.50 |
| 3.7 V LiPo, 400–600 mAh (e.g. 503035), fits the AA bay | 1 | $6–8 |
| Mini slide switch (SPDT), battery cut-off | 1 | $0.50 |
| Resistors 1 MΩ × 2 + 100 nF capacitor (battery divider) | 1 set | $0.50 |
| 30 AWG wire-wrap wire (Kynar) | 1 spool | $5 |
| Old cable-box IR remote (thrift store or eBay) | 1 | $2–10 |
| Kapton tape, hot glue, flux | — | on hand |
| **Total** | | **≈ $25** |

- Optional: 1N4148 diodes (about $0.05 each), only if you ever want reliable multi-key combos. Single-key presses don't need them.

## 3. Wiring

### Gutting the remote
- Open the shell. Find the IR controller chip and trace every key-matrix line from the carbon pads to the chip pins.
- Map the matrix with a multimeter in continuity mode: press each key and note which two lines connect. Record this as a table of key → (row line, column line).
- Remove the IR chip, the IR LED and the coin-cell or AA contacts. Keep the PCB with its carbon-pad traces.
- Pick the lines that cover the keys in §4. Lines that only serve unused keys (VCR, TV input, etc.) can stay unwired.

### Key matrix → XIAO ESP32-S3

Rows must be RTC-capable GPIOs (GPIO0–21) so they can wake the chip.

| XIAO pin | GPIO | Use |
|---|---|---|
| D0 | 1 | Row R1 (input, pull-up, wake) |
| D1 | 2 | Row R2 |
| D2 | 3 | Row R3 |
| D3 | 4 | Row R4 |
| D4 | 5 | Row R5 |
| D5 | 6 | Column C1 (output) |
| D6 | 43 | Column C2 (not RTC; held low in sleep via `gpio_deep_sleep_hold_en`) |
| D7 | 44 | Column C3 (same as C2; also UART TX at boot, which is harmless) |
| D8 | 7 | Column C4 |
| D9 | 8 | Column C5 |
| D10 | 9 | Battery sense (ADC1) |
| GPIO21 (onboard LED) | 21 | Status LED |

- Solder 30 AWG wire from each matrix line's old chip pad to the XIAO. Tape the XIAO to the PCB with Kapton and hot-glue the wires for strain relief.
- If the remote's matrix is "more rows than columns", swap roles: the wake side (rows) just needs to be on RTC pins.
- Bench-check that C2 and C3 really hold low in deep sleep. If they don't, swap them with two of the rows' RTC pins and drop to 4 rows.

### Battery and charger
- LiPo + → slide switch → XIAO `BAT+` pad (underside). LiPo − → `BAT−`.
- The XIAO charges the LiPo from USB-C (about 100 mA). Cut a slot in the shell for USB-C, or charge with the battery door open.
- Battery sense: `BAT+` → 1 MΩ → D10 → 1 MΩ → GND, with 100 nF from D10 to GND. This reads half the battery voltage and draws about 2 µA.
- Put the LiPo in the old AA bay, insulated with Kapton.

### Wake on keypress
- Before deep sleep: drive all columns LOW and hold them (`gpio_hold_en` + `gpio_deep_sleep_hold_en`). Enable RTC pull-ups on the rows (`rtc_gpio_pullup_en`).
- Wake: `esp_sleep_enable_ext1_wakeup(ROW_MASK, ESP_EXT1_WAKEUP_ANY_LOW)`. Any key press pulls its row low and wakes the chip.
- On wake: release the holds, read `esp_sleep_get_ext1_wakeup_status()` to learn the row, scan once to find the key, then queue it (see §5).

## 4. Key map (checked against the TV app)

Source: `tv-app/.../ui/LiveTvScreen.kt` and `MainActivity.kt` (REQ-018, REQ-019). HID → Android goes through the Linux `hid-input` table and Android's `Generic.kl`.

| Button | HID report (page:usage) | Android keycode | What the app does |
|---|---|---|---|
| 0–9 | Keyboard 0x27, 0x1E–0x26 | `KEYCODE_0`–`9` | Digit entry; tunes after a 2 s pause (handled) |
| Up / Down | Keyboard 0x52 / 0x51 | `DPAD_UP` / `DPAD_DOWN` | Live: CH+/CH−. Guide: move row (handled) |
| Left / Right | Keyboard 0x50 / 0x4F | `DPAD_LEFT` / `DPAD_RIGHT` | Guide: move time. Live: nothing |
| OK | Keyboard 0x28 (Enter) | `ENTER` | Live: open Guide. Guide: select or close details (handled) |
| Back | Consumer 0x0224 (AC Back) | `BACK` | Closes details or Guide. **Live: leaves the app** (gap) |
| CH+ / CH− | Consumer 0x009C / 0x009D | `CHANNEL_UP` / `CHANNEL_DOWN` | Live: next or previous channel (handled). Guide: ignored |
| Guide | Consumer 0x008D (Program Guide) | `GUIDE` | Toggles the Guide (handled; see gap 1) |
| Menu (fallback Guide) | Consumer 0x0040 | `MENU` | Toggles the Guide (handled) |
| Info / Display | Consumer 0x0060 | `INFO` | Not handled (gap) |
| Last / Recall | Consumer 0x0083 | `LAST_CHANNEL` | Not handled (gap) |
| Home | Consumer 0x0223 | `HOME` | System: Google TV home |
| Power | Consumer 0x0030 | `POWER` | System: box sleeps, TV off via HDMI-CEC |
| Vol+ / Vol− / Mute | Consumer 0x00E9 / 0x00EA / 0x00E2 | `VOLUME_*` | System: TV volume via CEC |

- Android auto-repeats held keys, so the firmware sends only press and release.
- Verify on the Onn with `adb shell getevent -lt`, or by watching `adb logcat` for key events, before closing up the shell.

### Gaps in the TV app (follow-ups, not part of this doc)
1. **`KEYCODE_GUIDE` may never reach the app.** The emulator swallows it, and Google TV may route it to its own guide. The app also maps `MENU`, so if Guide doesn't work on the Onn, flash the Guide button as Consumer 0x0040.
2. **Back on live TV exits AnjTV** to Google TV home. A cable box would ignore it, or cancel digit entry.
3. **No way to commit digits early.** OK during digit entry opens the Guide instead of tuning now.
4. **No Last/Recall** (`LAST_CHANNEL`) and **no Info** (`INFO`, to show the banner again).
5. **CH+/CH− in the Guide** do nothing. They could page the rows.
- Each of these is a small tweak to REQ-018 or REQ-019 (a direct update with a changelog line), and they can be done in one TV-app change.

## 5. Firmware plan

- **Stack:** PlatformIO, Arduino-ESP32 3.x, NimBLE-Arduino 2.x. Code goes in `firmware/esp32-remote/` when built.
- **Why not ESP32-BLE-Keyboard as-is:** its media report is a fixed 16-key bitmap with no Channel, Guide, Back or Info usages. Build the HID service on `NimBLEHIDDevice` with a custom report map:
  - Report 1: boot-style keyboard (modifier + 6 keys).
  - Report 2: consumer control, one 16-bit usage (logical 0–0x3FF).
  - Plus the Battery Service (0x180F), so Android shows the remote's battery level.
- **Modules:** `keymap.h` (matrix position → {page, usage}), `matrix.cpp`, `hid.cpp`, `power.cpp`, `main.cpp`.

### Matrix scan
- Columns are outputs, idle high; rows are inputs with pull-ups. Every 10 ms, pull each column low in turn and read the rows.
- Debounce: a key state must be stable for 3 scans (about 30 ms).
- Single-key policy: act on the first key down and ignore others until it is released. This means no diodes and no ghosting.

### BLE HID
- Device name "AnjTV Remote", appearance 0x03C1 (keyboard), so Android always accepts it as an input device.
- Security: bonding, "Just Works" (IO capability NoInputNoOutput), LE Secure Connections. NimBLE stores bonds in NVS.
- On key down: send the keyboard or consumer report. On key up: send an empty report.

### Pairing and reconnecting
- **No bonds:** open advertising for 2 minutes, LED blinking slowly.
- **Bonded:** advertise only to the bonded host (filter accept list), fast (30 ms interval) for 30 s after a wake. The Onn reconnects automatically.
- **Re-pair:** hold Back + OK for 3 s to clear bonds and advertise openly. The LED blinks fast.
- **Wake key buffering:** queue the key that woke the chip, and any keys pressed while connecting (up to 8). Send them once the host has subscribed to notifications. Drop them if there is no connection within 5 s.

### Power saving
- **Active (connected):** connection interval 15–30 ms. After 10 s with no key press, request peripheral latency of about 30 so the radio sleeps more.
- **Light sleep:** enable automatic light sleep (`esp_pm_configure`, `light_sleep_enable`) if the Arduino build supports it with BLE. If not, skip it.
- **Deep sleep:** after 2 minutes idle (a constant in the firmware), disconnect, hold the columns low, arm ext1 and sleep.
- **Battery:** read D10 at wake and every minute (×2 for the divider), and report a percentage. Below 3.4 V, blink the LED 3 times on each press. Below 3.2 V, go to deep sleep immediately.
- **Rough budget:** about 14 µA asleep and tens of mA briefly when active. Expect weeks to months per charge on 500 mAh, depending on use. Measure with a USB power meter.
- **Trade-off:** each wake from deep sleep costs about 0.5–2 s to reconnect before the first key lands. A longer idle timeout means less lag but more drain. The nRF52840 avoids this.

## 6. Pairing with the Onn
1. Flash the firmware and power the remote. The LED blinks slowly (pairing mode).
2. On the Onn: **Settings → Remotes & Accessories → Pair remote or accessory**.
3. Select **AnjTV Remote** and confirm. No PIN is needed ("Just Works").
4. Dismiss any "physical keyboard" or layout notification.
5. Open AnjTV and test each key against §4.

- A physical keyboard can hide the on-screen keyboard in text fields (the app's setup screen). Use the Onn remote there, or turn on Settings → System → Keyboard → "Show on-screen keyboard".
- To pair again: remove the remote under Remotes & Accessories, then hold Back + OK on the remote.
- The Onn's own remote keeps working alongside this one.

## Appendix: IR bridge (keep the original remote)

Instead of gutting the remote, leave it untouched and put an ESP32 with an IR receiver by the TV. The ESP32 turns IR codes into the same BLE HID reports.

- **Parts:** any ESP32-S3 or ESP32 dev board (about $8), a TSOP38238 38 kHz receiver (about $2), a 100 Ω resistor and a 4.7 µF capacitor, and a USB power supply.
- **Wiring:**
  - TSOP `OUT` → any GPIO (internal pull-up).
  - `VS` → 3V3 through 100 Ω, with 4.7 µF from `VS` to GND (the datasheet's filter).
  - `GND` → GND.
- **Firmware:**
  - IRremoteESP8266 decodes NEC, RC5, RC6 and most cable-box protocols, with raw capture as a fallback.
  - A "learn" build prints each button's code over serial. Paste the codes into a code → {page, usage} table.
  - Reuse the HID and pairing parts of §5. Skip the matrix and power parts, because it runs on USB power and stays connected.
- **Pros:** no soldering inside the remote, works with any IR remote, and never has wake lag.
- **Cons:** an extra box near the TV, IR line of sight, and some vintage remotes use odd protocols that need raw matching.
