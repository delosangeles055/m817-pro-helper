# M817 PRO Helper

A small Windows app for configuring the **KLYAMOOR / Redragon M817 PRO** gaming mouse. It's for when the official Redragon software says **"NO MOUSE DETECTED"**.

The M817 PRO uses a CompX chip (USB vendor ID `3554`). Redragon's Windows software only looks for Redragon's older vendor ID (`25A7`), so it never finds this mouse. M817 PRO Helper talks to the mouse directly over its HID settings channel. It works over the USB cable and over the 2.4 GHz receiver.

| Connection | USB ID |
|---|---|
| USB-C cable | `3554:F511` |
| 2.4 GHz receiver | `3554:F5D5` |

## Features

**The app:**
- Dark theme with on/off switches.
- **Live mouse preview:**
  - **Top view:** the buttons light up as you press them.
  - **Bottom view:** the DPI dot next to the sensor shows the active stage's colour.
- Drawn in code, so it adds almost no memory (about 25 MB in total).

**On the mouse** (saved in the mouse's own memory, so it keeps working on any PC):
- DPI stages: up to 6 stages, each with its own DPI dot colour, plus the active stage
- Polling rate: 125 to 8000 Hz
- Lift-off distance: 1 mm or 2 mm
- Debounce time, angle snapping, motion sync, ripple control
- Lighting, under "Advanced": the M817 PRO itself has no RGB lights, only the DPI dot. These settings are kept for CompX mice that do have lighting.
- Backup and restore of the mouse's settings memory. A backup is made automatically before the first save of each session.

**On Windows:**
- **Buttons:** remap the middle and side buttons to keys, media keys, clicks or multi-step macros.
- **Pointer:** pointer speed, enhance pointer precision, scroll lines, double-click speed and left-handed mode.
- **Battery icon in the system tray:**
  - Shows the battery % and whether the mouse is charging.
  - Warns at 20% and 10%.
  - When the mouse is asleep, it shows the last reading greyed out.
- Optional start with Windows (minimized to the tray).

Every write is read back from the mouse and checked. The app refuses DPI values the mouse can't store.

## Requirements

- Windows 10 or 11
- Python 3.10 or newer from [python.org](https://www.python.org/), with Tk (included by default). No other packages are needed; everything uses `ctypes` and the standard library.

## Run it

```powershell
py -3 "M817 PRO Helper.pyw"
```

Optional: build `M817 PRO Helper.exe`, so Task Manager shows the app's name instead of `pythonw.exe`:

```powershell
py -3 make_exe.py
```

This copies `pythonw.exe` from your Python install, renames it and rewrites its version info. It still uses your installed Python, so re-run it after upgrading Python to a new version.

## Tests

The encoder tests run offline and don't need the mouse:

```powershell
py -3 tests/test_encoding.py
```

## Files

| File | What it is |
|---|---|
| `M817 PRO Helper.pyw` | The app (Tk GUI, button remapping, pointer settings) |
| `compx.py` | CompX protocol: HID transport, settings memory map, DPI encoding |
| `tray.py` | System-tray battery icon (Win32 via `ctypes`) |
| `ui.py` | Dark theme, toggle switches, mouse preview, app icon (drawn in code) |
| `make_exe.py` | Builds the renamed launcher exe |
| `PROTOCOL.md` | What's known about the protocol and the settings memory layout |

## Known limits

- **DPI:** values from 50 to 10880 work, plus exactly 16000 and 24000. The encoding of other values above 10880 isn't known yet.
- **Lighting effects:** they're numbered 0–10, because their names aren't known yet.
- **Bluetooth:** settings can't be changed over Bluetooth. Use the cable or the receiver.
- **Windows button remapping and gaming:** remapping a button on the Buttons tab installs a low-level Windows mouse hook. The hook sees every mouse event, including movement, and runs Python code for it. With no buttons remapped, the hook only runs while the app window is in front, for the live preview. For high polling rates (4000 or 8000 Hz) in games, leave the buttons unmapped. The "On the mouse" settings don't use the hook.
- **Other mice:** only tested on one M817 PRO. Other CompX mice may use a different settings layout. Make a backup first.

**Use at your own risk.** This is unofficial software, not affiliated with Redragon or KLYAMOOR.

## Credits

- **Built with [Claude](https://claude.com/claude-code) (Anthropic's AI assistant) in Claude Code.** Claude did the following, working with the mouse's owner, who tested every step on the real mouse:
  - Researched the protocol and mapped the settings memory.
  - Worked out the DPI encoding.
  - Wrote the app, the tray icon and the exe builder.
- **[fallen-lobo-driver](https://github.com/RDSM243/fallen-lobo-driver)** by RDSM243 documents the CompX command set for the Fallen Lobo Wireless, which shares this mouse's wired ID (`3554:F511`). Its documentation was the starting point for the frame format, checksum and commands. This project's code was written separately.
- **[libratbag issue #1854](https://github.com/libratbag/libratbag/issues/1854):** a report on the Redragon M917 GB Pro. It explains why Redragon's software misses CompX mice and identifies the shared `3554:F5D5` receiver.
- **[Wireless-Device-Battery-Monitor](https://github.com/ferloom/Wireless-Device-Battery-Monitor)** issues [#87](https://github.com/ferloom/Wireless-Device-Battery-Monitor/issues/87) and [#322](https://github.com/ferloom/Wireless-Device-Battery-Monitor/issues/322), and **[HaloBattery PR #200](https://github.com/HeyOkay/HaloBattery/pull/200):** notes on CompX receivers and battery reporting.
- **The mouse's box:** its DPI list (1000/2000/4000/8000/16000/24000) confirmed the high-range DPI values.

## License

[MIT](LICENSE)
