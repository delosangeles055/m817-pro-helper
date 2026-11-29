# CompX settings protocol (as seen on the M817 PRO)

These notes come from testing one M817 PRO. The frame format and command numbers match the [fallen-lobo-driver](https://github.com/RDSM243/fallen-lobo-driver) documentation. The settings memory map below was worked out on this mouse.

## Channel

HID interface with usage page `0xFF02`, usage `2`, and 17-byte output/input reports, ID `0x08`. The same channel exists on the cable (`3554:F511`) and on the receiver (`3554:F5D5`).

## Frame

| Byte | Meaning |
|---|---|
| 0 | `0x08` report ID |
| 1 | command |
| 2 | `0` |
| 3–4 | address, big-endian |
| 5 | length (max 10) |
| 6–15 | payload |
| 16 | checksum = `(0x55 - sum(bytes 0..15)) & 0xFF` |

The reply echoes the command and address.

## Commands

| Cmd | Name | Reply |
|---|---|---|
| `0x03` | online | `r[6]` = 1 if the mouse is reachable (via the receiver it can be asleep) |
| `0x04` | battery | `r[6]` = percent, `r[7]` = charging, `r[8..9]` = millivolts (big-endian) |
| `0x07` | write memory | writes `len` bytes at `addr` |
| `0x08` | read memory | `len` bytes at `addr`, in `r[6..]` |
| `0x12` | firmware version | |

When the mouse is asleep, the receiver doesn't answer battery requests.

## Field format

Every field in the settings memory is its value bytes plus one checksum byte, computed like the frame checksum: `(0x55 - sum(value)) & 0xFF`.

## Settings memory map (0x00–0xBC)

| Addr | Size | Setting |
|---|---|---|
| `0x00` | 1+1 | polling: `08`=125, `04`=250, `02`=500, `01`=1000, `10`=2000, `20`=4000, `40`=8000 Hz |
| `0x02` | 1+1 | number of DPI stages in use |
| `0x04` | 1+1 | active stage (0-based) |
| `0x08` | 1+1 | lift-off: 0 = 1 mm, 1 = 2 mm |
| `0x0C + 4i` | 3+1 | DPI of stage *i* (see below) |
| `0x2C + 4i` | 3+1 | stage *i* LED colour, R G B |
| `0x4C`–`0x52` | 1+1 each | DPI LED: mode, brightness, speed, enable |
| `0x60 + 4i` | 3+1 | button *i* mapping |
| `0xA0` | 6+1 | lighting: mode, R, G, B, speed (1–10), brightness (1–10) |
| `0xA7` | 1+1 | lighting enable |
| `0xA9` | 1+1 | debounce (ms) |
| `0xAB` | 1+1 | motion sync |
| `0xAD` | 1+1 | sleep time |
| `0xAF` | 1+1 | ripple control |
| `0xB1` | 1+1 | angle snapping |
| `0xB3`, `0xB5`, `0xB7`, `0xB9` | 1+1 each | sensor flag, moving-off, performance time, sensor mode |

## DPI encoding

A DPI field holds `[lo, lo, (hi << 4) | hi, checksum]`, where `raw = lo | (hi << 8)`.

- **Linear range:** `raw = round(dpi * 3 / 128)`, for raw values 1–255, which is about 50 to 10880 DPI. The factory values 1000/2000/4000/8000 are stored as 23/47/94/188.
- **High range:** 16000 is stored as `0x28D` and 24000 as `0x38D`. How other high values are encoded is unknown, so the app only writes these two.
