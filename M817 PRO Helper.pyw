"""
M817 PRO Helper
A PC-side companion for the KLYAMOOR / Redragon M817 PRO (CompX chip, VID 3554).

  * Buttons tab: remap the middle button and the two side buttons to keys, media keys,
    mouse clicks or multi-step macros (done in Windows)
  * Pointer tab: Windows pointer speed, pointer precision, scroll lines,
    double-click speed and primary-button swap
  * On the mouse tab: settings stored in the mouse's own memory (via compx.py):
    DPI stages and colours, polling rate, lift-off, angle snapping, motion sync,
    debounce, lighting; backup and restore
  * shows whether the mouse is connected (wired / 2.4G / Bluetooth)

Action syntax (steps separated by commas):
  ctrl+c                  key or key combo (held while the button is held)
  wait 100                pause in milliseconds
  text "hello"            types text  (\n = Enter, \" = quote)
  click left|right|middle mouse click (held while the button is held)
  doubleclick left        double click
  default                 leave the button alone
  disabled                button does nothing
"""
import ctypes
import ctypes.wintypes as wt
import json
import os
import queue
import re
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, colorchooser, filedialog
import winreg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import compx  # noqa: E402
from tray import Tray  # noqa: E402

BACKUP_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "backup")

APP_NAME = "M817 PRO Helper"
APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
CFG_PATH = os.path.join(APP_DIR, "settings.json")
MOUSE_VID = "3554"
MOUSE_PIDS = {"f511": "wired (USB-C)", "f5d5": "2.4G receiver"}

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
ULONG_PTR = ctypes.c_size_t

# --------------------------------------------------------------------------
# SendInput
# --------------------------------------------------------------------------
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]

class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]

class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]

class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("mi", MOUSEINPUT), ("hi", HARDWAREINPUT)]

class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]

INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
KEYEVENTF_EXTENDEDKEY, KEYEVENTF_KEYUP, KEYEVENTF_UNICODE = 0x1, 0x2, 0x4
MOUSE_FLAGS = {"left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040)}
EXTENDED_VKS = {0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x27, 0x28, 0x2C, 0x2D, 0x2E,
                0x5B, 0x5C, 0x5D, 0x6F, 0x90, 0xA3, 0xA5}

user32.SendInput.argtypes = (wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wt.UINT
user32.MapVirtualKeyW.argtypes = (wt.UINT, wt.UINT)
user32.MapVirtualKeyW.restype = wt.UINT


def _send(*inputs):
    arr = (INPUT * len(inputs))(*inputs)
    user32.SendInput(len(inputs), arr, ctypes.sizeof(INPUT))


def key_event(vk, up=False):
    flags = KEYEVENTF_KEYUP if up else 0
    if vk in EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    scan = user32.MapVirtualKeyW(vk, 0)
    _send(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(vk, scan, flags, 0, 0)))


def press_keys(vks):
    for vk in vks:
        key_event(vk)
        time.sleep(0.005)


def release_keys(vks):
    for vk in reversed(vks):
        key_event(vk, up=True)
        time.sleep(0.005)


def mouse_button(name, up=False):
    down_flag, up_flag = MOUSE_FLAGS[name]
    _send(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, up_flag if up else down_flag, 0, 0)))


def type_text(text):
    for ch in text:
        if ch == "\n":
            key_event(0x0D); key_event(0x0D, up=True)
            continue
        units = ch.encode("utf-16-le")
        for i in range(0, len(units), 2):
            code = int.from_bytes(units[i:i + 2], "little")
            _send(INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE, 0, 0)),
                  INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0, 0)))
        time.sleep(0.004)

# --------------------------------------------------------------------------
# Key names and action parsing
# --------------------------------------------------------------------------
KEYMAP = {
    "ctrl": 0x11, "control": 0x11, "shift": 0x10, "alt": 0x12, "win": 0x5B, "windows": 0x5B,
    "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B, "tab": 0x09, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "ins": 0x2D,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pgup": 0x21, "pagedown": 0x22, "pgdn": 0x22,
    "left": 0x25, "up": 0x26, "right": 0x27, "down": 0x28,
    "printscreen": 0x2C, "prtsc": 0x2C, "capslock": 0x14, "numlock": 0x90, "scrolllock": 0x91,
    "pause": 0x13, "menu": 0x5D, "apps": 0x5D,
    "volume_mute": 0xAD, "mute": 0xAD, "volume_down": 0xAE, "volume_up": 0xAF,
    "next_track": 0xB0, "prev_track": 0xB1, "media_stop": 0xB2, "play_pause": 0xB3,
    "browser_back": 0xA6, "browser_forward": 0xA7, "browser_refresh": 0xA8,
    "browser_home": 0xAC, "calculator": 0xB7, "mail": 0xB4,
    "minus": 0xBD, "-": 0xBD, "equals": 0xBB, "plus": 0xBB, "=": 0xBB, "comma": 0xBC, ",": 0xBC,
    "period": 0xBE, ".": 0xBE, "slash": 0xBF, "/": 0xBF, "semicolon": 0xBA, ";": 0xBA,
    "quote": 0xDE, "'": 0xDE, "backslash": 0xDC, "\\": 0xDC, "[": 0xDB, "]": 0xDD,
    "backtick": 0xC0, "`": 0xC0,
    "num0": 0x60, "num1": 0x61, "num2": 0x62, "num3": 0x63, "num4": 0x64, "num5": 0x65,
    "num6": 0x66, "num7": 0x67, "num8": 0x68, "num9": 0x69,
}
for _c in "abcdefghijklmnopqrstuvwxyz0123456789":
    KEYMAP[_c] = ord(_c.upper())
for _n in range(1, 25):
    KEYMAP[f"f{_n}"] = 0x6F + _n

STEP_RE = re.compile(r'\s*(text\s*"((?:[^"\\]|\\.)*)"|[^,]+)\s*(?:,|$)', re.I)


def _unescape(raw):
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t"}.get(m.group(1), m.group(1)), raw)


def parse_action(action):
    """Turn an action string into a list of steps. Raises ValueError on bad input."""
    s = action.strip()
    low = s.lower()
    if low in ("", "default"):
        return "default"
    if low == "disabled":
        return "disabled"
    steps, pos = [], 0
    while pos < len(s):
        m = STEP_RE.match(s, pos)
        if not m or m.end() == pos:
            raise ValueError(f"Can't read the action near: {s[pos:pos + 20]!r}")
        pos = m.end()
        tok = m.group(1).strip()
        if not tok:
            continue
        if m.group(2) is not None:
            steps.append(("text", _unescape(m.group(2))))
            continue
        if tok.lower().startswith("text"):
            raise ValueError('Put text in quotes, like: text "hello"')
        w = re.fullmatch(r"wait\s+(\d+)", tok, re.I)
        if w:
            steps.append(("wait", min(int(w.group(1)), 10000)))
            continue
        c = re.fullmatch(r"(double)?click\s+(left|right|middle)", tok, re.I)
        if c:
            steps.append(("dclick" if c.group(1) else "click", c.group(2).lower()))
            continue
        vks = []
        for part in tok.lower().split("+"):
            name = part.strip().replace(" ", "_")
            if name not in KEYMAP:
                raise ValueError(f'Unknown key "{part.strip()}"')
            vks.append(KEYMAP[name])
        steps.append(("combo", vks))
    if not steps:
        return "default"
    return steps


def run_steps(steps):
    for kind, val in steps:
        if kind == "combo":
            press_keys(val); time.sleep(0.02); release_keys(val)
        elif kind == "text":
            type_text(val)
        elif kind == "wait":
            time.sleep(val / 1000)
        elif kind == "click":
            mouse_button(val); time.sleep(0.02); mouse_button(val, up=True)
        elif kind == "dclick":
            for _ in range(2):
                mouse_button(val); time.sleep(0.02); mouse_button(val, up=True); time.sleep(0.05)
        time.sleep(0.01)

# --------------------------------------------------------------------------
# Low-level mouse hook
# --------------------------------------------------------------------------
class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]

WH_MOUSE_LL = 14
WM_MBUTTONDOWN, WM_MBUTTONUP = 0x0207, 0x0208
WM_XBUTTONDOWN, WM_XBUTTONUP = 0x020B, 0x020C
WM_QUIT = 0x0012
LLMHF_INJECTED = 0x1 | 0x2

HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.SetWindowsHookExW.argtypes = (ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD)
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.CallNextHookEx.argtypes = (ctypes.c_void_p, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = (ctypes.c_void_p,)
user32.GetMessageW.argtypes = (ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT)
user32.PostThreadMessageW.argtypes = (wt.DWORD, wt.UINT, wt.WPARAM, wt.LPARAM)
kernel32.GetModuleHandleW.argtypes = (wt.LPCWSTR,)
kernel32.GetModuleHandleW.restype = wt.HMODULE

BUTTON_NAMES = {"middle": "Middle (wheel click)", "back": "Side button: Back", "forward": "Side button: Forward"}


class Remapper:
    def __init__(self):
        self.enabled = True
        self.actions = {}          # button -> parsed steps / "default" / "disabled"
        self.last_button = None
        self.last_error = None
        self._held = {}
        self._swallowed = set()
        self._q = queue.Queue()
        self._tid = None
        self._proc = HOOKPROC(self._hook)
        threading.Thread(target=self._worker, daemon=True).start()
        self._hook_thread = threading.Thread(target=self._loop, daemon=True)
        self._hook_thread.start()

    def _loop(self):
        self._tid = kernel32.GetCurrentThreadId()
        hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._proc, kernel32.GetModuleHandleW(None), 0)
        if not hook:
            self.last_error = f"Could not install the mouse hook (error {ctypes.get_last_error()})"
            return
        msg = wt.MSG()
        while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        user32.UnhookWindowsHookEx(hook)

    def stop(self):
        if self._tid:
            user32.PostThreadMessageW(self._tid, WM_QUIT, 0, 0)
        self._q.put(None)

    def _hook(self, code, wparam, lparam):
        try:
            if code == 0:
                info = MSLLHOOKSTRUCT.from_address(lparam)
                if not (info.flags & LLMHF_INJECTED):
                    btn = None
                    if wparam in (WM_MBUTTONDOWN, WM_MBUTTONUP):
                        btn, down = "middle", wparam == WM_MBUTTONDOWN
                    elif wparam in (WM_XBUTTONDOWN, WM_XBUTTONUP):
                        btn = {1: "back", 2: "forward"}.get((info.mouseData >> 16) & 0xFFFF)
                        down = wparam == WM_XBUTTONDOWN
                    if btn:
                        if down:
                            self.last_button = btn
                            act = self.actions.get(btn, "default") if self.enabled else "default"
                            if act != "default":
                                self._swallowed.add(btn)
                                self._q.put((btn, True, act))
                                return 1
                        elif btn in self._swallowed:
                            self._swallowed.discard(btn)
                            self._q.put((btn, False, None))
                            return 1
        except Exception as e:  # never let an exception escape into Windows
            self.last_error = str(e)
        return user32.CallNextHookEx(None, code, wparam, lparam)

    def _worker(self):
        while True:
            item = self._q.get()
            if item is None:
                return
            btn, down, act = item
            try:
                if down:
                    if act == "disabled":
                        continue
                    if len(act) == 1 and act[0][0] in ("combo", "click"):
                        kind, val = act[0]
                        if kind == "combo":
                            press_keys(val)
                        else:
                            mouse_button(val)
                        self._held[btn] = act[0]
                    else:
                        run_steps(act)
                else:
                    held = self._held.pop(btn, None)
                    if held:
                        if held[0] == "combo":
                            release_keys(held[1])
                        else:
                            mouse_button(held[1], up=True)
            except Exception as e:
                self.last_error = str(e)

# --------------------------------------------------------------------------
# Windows pointer settings
# --------------------------------------------------------------------------
SPI_GETMOUSE, SPI_SETMOUSE = 0x0003, 0x0004
SPI_GETMOUSESPEED, SPI_SETMOUSESPEED = 0x0070, 0x0071
SPI_GETWHEELSCROLLLINES, SPI_SETWHEELSCROLLLINES = 0x0068, 0x0069
SPIF_SAVE = 0x01 | 0x02
SPI = user32.SystemParametersInfoW
SPI.argtypes = (wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT)
SPI.restype = wt.BOOL


def get_pointer_settings():
    speed = ctypes.c_int(); SPI(SPI_GETMOUSESPEED, 0, ctypes.byref(speed), 0)
    acc = (ctypes.c_int * 3)(); SPI(SPI_GETMOUSE, 0, acc, 0)
    lines = ctypes.c_uint(); SPI(SPI_GETWHEELSCROLLLINES, 0, ctypes.byref(lines), 0)
    swapped = bool(user32.GetSystemMetrics(23))  # SM_SWAPBUTTON
    return {"speed": speed.value, "precision": bool(acc[2]), "scroll": int(lines.value),
            "dclick": int(user32.GetDoubleClickTime()), "swap": swapped}


def set_pointer_settings(s):
    SPI(SPI_SETMOUSESPEED, 0, ctypes.c_void_p(int(s["speed"])), SPIF_SAVE)
    acc = (ctypes.c_int * 3)(6, 10, 1 if s["precision"] else 0)
    if not s["precision"]:
        acc[0] = acc[1] = 0
    SPI(SPI_SETMOUSE, 0, acc, SPIF_SAVE)
    SPI(SPI_SETWHEELSCROLLLINES, int(s["scroll"]), None, SPIF_SAVE)
    user32.SetDoubleClickTime(int(s["dclick"]))
    user32.SwapMouseButton(bool(s["swap"]))
    # persist double-click and swap across restarts
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Mouse", 0, winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, "DoubleClickSpeed", 0, winreg.REG_SZ, str(int(s["dclick"])))
            winreg.SetValueEx(k, "SwapMouseButtons", 0, winreg.REG_SZ, "1" if s["swap"] else "0")
    except OSError:
        pass

WINDOWS_DEFAULTS = {"speed": 10, "precision": True, "scroll": 3, "dclick": 500, "swap": False}

# --------------------------------------------------------------------------
# Mouse connection status (Raw Input device list)
# --------------------------------------------------------------------------
class RAWINPUTDEVICELIST(ctypes.Structure):
    _fields_ = [("hDevice", wt.HANDLE), ("dwType", wt.DWORD)]

user32.GetRawInputDeviceList.argtypes = (ctypes.POINTER(RAWINPUTDEVICELIST), ctypes.POINTER(wt.UINT), wt.UINT)
user32.GetRawInputDeviceInfoW.argtypes = (wt.HANDLE, wt.UINT, ctypes.c_void_p, ctypes.POINTER(wt.UINT))
RIDI_DEVICENAME = 0x20000007


def mouse_connection():
    n = wt.UINT(0)
    size = ctypes.sizeof(RAWINPUTDEVICELIST)
    user32.GetRawInputDeviceList(None, ctypes.byref(n), size)
    if not n.value:
        return []
    arr = (RAWINPUTDEVICELIST * n.value)()
    got = user32.GetRawInputDeviceList(arr, ctypes.byref(n), size)
    found = set()
    for i in range(max(0, int(got) if got != 0xFFFFFFFF else 0)):
        if arr[i].dwType != 0:  # RIM_TYPEMOUSE
            continue
        ln = wt.UINT(0)
        user32.GetRawInputDeviceInfoW(arr[i].hDevice, RIDI_DEVICENAME, None, ctypes.byref(ln))
        buf = ctypes.create_unicode_buffer(ln.value + 1)
        user32.GetRawInputDeviceInfoW(arr[i].hDevice, RIDI_DEVICENAME, buf, ctypes.byref(ln))
        name = buf.value.lower()
        if f"vid_{MOUSE_VID}" in name:
            for pid, label in MOUSE_PIDS.items():
                if f"pid_{pid}" in name:
                    found.add(label)
        elif MOUSE_VID in name and ("00001124" in name or "bth" in name):
            found.add("Bluetooth")
    return sorted(found)

# --------------------------------------------------------------------------
# Settings file and startup
# --------------------------------------------------------------------------
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def load_cfg():
    try:
        with open(CFG_PATH, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_cfg(cfg):
    os.makedirs(APP_DIR, exist_ok=True)
    tmp = CFG_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CFG_PATH)


def startup_command():
    own = os.path.join(os.path.dirname(os.path.abspath(__file__)), APP_NAME + ".exe")   # built by make_exe.py
    exe = own if os.path.exists(own) else sys.executable
    if exe.lower().endswith("python.exe"):
        exe = exe[:-10] + "pythonw.exe"
    return f'"{exe}" "{os.path.abspath(__file__)}" --minimized'


def get_startup():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP_NAME)
            return True
    except OSError:
        return False


def set_startup(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP_NAME, 0, winreg.REG_SZ, startup_command())
        else:
            try:
                winreg.DeleteValue(k, APP_NAME)
            except OSError:
                pass

# --------------------------------------------------------------------------
# GUI
# --------------------------------------------------------------------------
PRESETS = [
    ("Default (no change)", "default"),
    ("Disabled", "disabled"),
    ("Browser back", "browser_back"),
    ("Browser forward", "browser_forward"),
    ("Copy", "ctrl+c"),
    ("Paste", "ctrl+v"),
    ("Cut", "ctrl+x"),
    ("Undo", "ctrl+z"),
    ("Redo", "ctrl+y"),
    ("Play / pause", "play_pause"),
    ("Next track", "next_track"),
    ("Previous track", "prev_track"),
    ("Volume up", "volume_up"),
    ("Volume down", "volume_down"),
    ("Mute", "volume_mute"),
    ("Switch window (Alt+Tab)", "alt+tab"),
    ("Show desktop", "win+d"),
    ("Task view", "win+tab"),
    ("Screenshot snip", "win+shift+s"),
    ("New tab", "ctrl+t"),
    ("Close tab", "ctrl+w"),
    ("Reopen closed tab", "ctrl+shift+t"),
    ("Double left click", "doubleclick left"),
    ("Hold Shift", "shift"),
    ("Hold Ctrl", "ctrl"),
    ("Push-to-talk (F13)", "f13"),
    ("Custom…", None),
]
DEFAULT_MAP = {"middle": "default", "back": "default", "forward": "default"}
HELP = ('Actions: a key or combo (ctrl+c, alt+tab, f13, play_pause), click left|right|middle, '
        'doubleclick left, wait 100, text "hello". Join steps with commas for a macro, '
        'e.g.  ctrl+a, wait 50, ctrl+c.  A single key or click is held for as long as you hold the button.')


DPI_CHOICES = ["400", "800", "1000", "1200", "1600", "2000", "2400", "3200", "4000", "5000",
               "6400", "8000", "10000", "16000", "24000"]
POLL_CHOICES = ["125", "250", "500", "1000", "2000", "4000", "8000"]


def save_backup(flash, tag="backup"):
    os.makedirs(BACKUP_DIR, exist_ok=True)
    path = os.path.join(BACKUP_DIR, f"flash-{tag}-{time.strftime('%Y%m%d-%H%M%S')}.json")
    with open(path, "w") as f:
        json.dump({"flash": {f"{a:04X}": flash[a:a + 16].hex() for a in range(0, len(flash), 16)}}, f, indent=1)
    return path


class OnboardTab:
    """Settings stored in the mouse's own memory."""

    def __init__(self, root, parent):
        self.root = root
        self.flash = None
        self.backed_up = False
        self.busy = False

        top = ttk.Frame(parent)
        top.pack(fill="x")
        self.read_btn = ttk.Button(top, text="Read from mouse", command=self.load)
        self.read_btn.pack(side="left")
        self.info = ttk.Label(top, text="", style="Muted.TLabel")
        self.info.pack(side="left", padx=10)

        # DPI stages
        df = ttk.LabelFrame(parent, text="DPI stages (the DPI button on the mouse cycles through these)", padding=10)
        df.pack(fill="x", pady=(10, 0))
        self.active = tk.IntVar(value=0)
        self.count = tk.IntVar(value=6)
        self.dpi_vars, self.swatches, self.colors = [], [], ["#000000"] * 6
        ttk.Label(df, text="Active").grid(row=0, column=0, sticky="w")
        ttk.Label(df, text="Colour").grid(row=0, column=1, padx=8)
        ttk.Label(df, text="DPI").grid(row=0, column=2, sticky="w")
        for i in range(6):
            ttk.Radiobutton(df, text=f"Stage {i + 1}", value=i, variable=self.active).grid(row=i + 1, column=0, sticky="w")
            sw = tk.Label(df, width=4, relief="solid", bd=1, cursor="hand2")
            sw.grid(row=i + 1, column=1, padx=8, pady=2)
            sw.bind("<Button-1>", lambda e, i=i: self.pick_stage_color(i))
            self.swatches.append(sw)
            v = tk.StringVar()
            ttk.Combobox(df, textvariable=v, values=DPI_CHOICES, width=8).grid(row=i + 1, column=2, sticky="w", pady=2)
            self.dpi_vars.append(v)
        ttk.Label(df, text="Stages in use").grid(row=1, column=3, sticky="e", padx=(30, 6))
        ttk.Spinbox(df, from_=1, to=6, textvariable=self.count, width=4, state="readonly").grid(row=1, column=4, sticky="w")
        ttk.Label(df, text=f"Any DPI from 50 to {compx.LINEAR_MAX_DPI} (steps of about 43), or exactly 16000 or 24000. "
                           "Click a colour to change it.", style="Muted.TLabel", wraplength=300,
                  justify="left").grid(row=2, column=3, rowspan=4, columnspan=2, sticky="nw", padx=(30, 0))

        # Performance
        sf = ttk.LabelFrame(parent, text="Performance", padding=10)
        sf.pack(fill="x", pady=(10, 0))
        self.poll = tk.StringVar()
        self.lod = tk.IntVar(value=1)
        self.angle = tk.BooleanVar()
        self.motion = tk.BooleanVar()
        self.ripple = tk.BooleanVar()
        self.debounce = tk.IntVar()
        ttk.Label(sf, text="Polling rate (Hz)").grid(row=0, column=0, sticky="w")
        ttk.Combobox(sf, textvariable=self.poll, values=POLL_CHOICES, state="readonly", width=7).grid(row=0, column=1, sticky="w", padx=8)
        ttk.Label(sf, text="Lift-off distance").grid(row=0, column=2, sticky="w", padx=(20, 0))
        lf = ttk.Frame(sf); lf.grid(row=0, column=3, sticky="w", padx=8)
        ttk.Radiobutton(lf, text="1 mm", value=1, variable=self.lod).pack(side="left")
        ttk.Radiobutton(lf, text="2 mm", value=2, variable=self.lod).pack(side="left", padx=6)
        ttk.Label(sf, text="Debounce (ms)").grid(row=1, column=0, sticky="w", pady=(6, 0))
        ttk.Spinbox(sf, from_=0, to=30, textvariable=self.debounce, width=5).grid(row=1, column=1, sticky="w", padx=8, pady=(6, 0))
        cf = ttk.Frame(sf); cf.grid(row=1, column=2, columnspan=2, sticky="w", padx=(20, 0), pady=(6, 0))
        ttk.Checkbutton(cf, text="Angle snapping", variable=self.angle).pack(side="left")
        ttk.Checkbutton(cf, text="Motion sync", variable=self.motion).pack(side="left", padx=10)
        ttk.Checkbutton(cf, text="Ripple control", variable=self.ripple).pack(side="left")
        ttk.Label(sf, text="Polling above 1000 Hz may not work on every connection; if tracking gets weird, set it back.",
                  style="Muted.TLabel").grid(row=2, column=0, columnspan=4, sticky="w", pady=(6, 0))

        # Lighting
        lf2 = ttk.LabelFrame(parent, text="Lighting", padding=10)
        lf2.pack(fill="x", pady=(10, 0))
        self.light_on = tk.BooleanVar()
        self.mode = tk.IntVar()
        self.bright = tk.IntVar()
        self.lspeed = tk.IntVar()
        self.light_color = "#000000"
        ttk.Checkbutton(lf2, text="Lights on", variable=self.light_on).grid(row=0, column=0, sticky="w")
        ttk.Label(lf2, text="Colour").grid(row=0, column=1, padx=(20, 6))
        self.light_sw = tk.Label(lf2, width=4, relief="solid", bd=1, cursor="hand2")
        self.light_sw.grid(row=0, column=2)
        self.light_sw.bind("<Button-1>", lambda e: self.pick_light_color())
        for col, (label, var, lo, hi) in enumerate((("Effect #", self.mode, 0, 10), ("Brightness", self.bright, 1, 10),
                                                    ("Speed", self.lspeed, 1, 10))):
            ttk.Label(lf2, text=label).grid(row=0, column=3 + col * 2, padx=(20, 6))
            ttk.Spinbox(lf2, from_=lo, to=hi, textvariable=var, width=4).grid(row=0, column=4 + col * 2)

        # Actions
        af = ttk.Frame(parent)
        af.pack(fill="x", pady=(12, 0))
        self.apply_btn = ttk.Button(af, text="Save to mouse", command=self.apply)
        self.apply_btn.pack(side="left")
        ttk.Button(af, text="Undo unsaved changes", command=lambda: self.flash and self.show(self.flash)).pack(side="left", padx=8)
        ttk.Button(af, text="Back up now", command=self.backup_now).pack(side="left")
        ttk.Button(af, text="Restore a backup…", command=self.restore).pack(side="left", padx=8)
        self.msg = ttk.Label(parent, text="", wraplength=620, justify="left")
        self.msg.pack(fill="x", pady=(8, 0))
        root.after(400, self.load)

    # ---- helpers
    def say(self, text, ok=True):
        self.msg.config(text=text, foreground="#1b5e20" if ok else "#b00020")

    def job(self, work, done, label):
        """Run mouse I/O off the UI thread."""
        if self.busy:
            return
        self.busy = True
        self.say(label)
        self.read_btn.state(["disabled"]); self.apply_btn.state(["disabled"])

        def run():
            try:
                with compx.LOCK:
                    m = compx.Mouse()
                    try:
                        res = work(m)
                        flash = m.read_flash()
                        link, batt = m.link, m.battery()
                    finally:
                        m.close()
                self.root.after(0, lambda: self._finish(done, res, flash, link, batt, None))
            except Exception as e:
                self.root.after(0, lambda e=e: self._finish(done, None, None, None, None, e))
        threading.Thread(target=run, daemon=True).start()

    def _finish(self, done, res, flash, link, batt, err):
        self.busy = False
        self.read_btn.state(["!disabled"]); self.apply_btn.state(["!disabled"])
        if err:
            self.say(f"Couldn't talk to the mouse: {err}", ok=False)
            return
        self.show(flash)
        b = f", battery {batt['percent']}%{' (charging)' if batt['charging'] else ''}" if batt else ""
        self.info.config(text=f"Connected via {link}{b}")
        self.say(done(res) if callable(done) else done)

    def show(self, flash):
        self.flash = flash
        s = compx.decode(flash)
        self.count.set(max(1, min(6, s["stages"])))
        self.active.set(min(s["active_stage"], 5))
        for i in range(6):
            d = s["dpi"][i]
            self.dpi_vars[i].set(str(d) if d else f"raw {s['dpi_raw'][i]}")
            self.colors[i] = s["stage_colors"][i]
            self.swatches[i].config(bg=self.colors[i])
        self.poll.set(str(s["polling_hz"] or 1000))
        self.lod.set(s["lod_mm"])
        self.debounce.set(s["debounce"])
        self.angle.set(bool(s["angle_snap"])); self.motion.set(bool(s["motion_sync"])); self.ripple.set(bool(s["ripple"]))
        self.light_on.set(bool(s["light_enable"]))
        L = s["light"]
        self.mode.set(L["mode"]); self.bright.set(L["brightness"]); self.lspeed.set(L["speed"])
        self.light_color = L["color"]; self.light_sw.config(bg=self.light_color)
        if s["bad_checksums"]:
            self.say("Note: some stored fields have bad checksums: " + ", ".join(s["bad_checksums"]), ok=False)

    def pick_stage_color(self, i):
        c = colorchooser.askcolor(self.colors[i], parent=self.root, title=f"Stage {i + 1} colour")[1]
        if c:
            self.colors[i] = c.upper(); self.swatches[i].config(bg=c)

    def pick_light_color(self):
        c = colorchooser.askcolor(self.light_color, parent=self.root, title="Lighting colour")[1]
        if c:
            self.light_color = c.upper(); self.light_sw.config(bg=c)

    @staticmethod
    def rgb(hexstr):
        h = hexstr.lstrip("#")
        return [int(h[k:k + 2], 16) for k in (0, 2, 4)]

    def edits(self):
        """Build the list of (addr, field bytes) that differ from what's on the mouse."""
        f = compx.field
        out = [(0x00, f([compx.POLLING[int(self.poll.get())]])),
               (0x02, f([self.count.get()])),
               (0x04, f([min(self.active.get(), self.count.get() - 1)])),
               (0x08, f([0 if self.lod.get() == 1 else 1])),
               (0xA0, f([self.mode.get() & 0xFF, *self.rgb(self.light_color), self.lspeed.get() & 0xFF,
                         self.bright.get() & 0xFF])),
               (0xA7, f([1 if self.light_on.get() else 0])),
               (0xA9, f([max(0, min(30, self.debounce.get()))])),
               (0xAB, f([1 if self.motion.get() else 0])),
               (0xAF, f([1 if self.ripple.get() else 0])),
               (0xB1, f([1 if self.angle.get() else 0]))]
        for i in range(6):
            txt = self.dpi_vars[i].get().strip().lower()
            cur = self.flash[0x0C + 4 * i:0x10 + 4 * i]
            if txt.startswith("raw"):
                out.append((0x0C + 4 * i, cur))
            else:
                try:
                    dpi = int(txt.replace(",", ""))
                except ValueError:
                    raise ValueError(f"Stage {i + 1}: \"{txt}\" isn't a number")
                try:
                    out.append((0x0C + 4 * i, compx.dpi_field(dpi)))
                except ValueError as e:
                    raise ValueError(f"Stage {i + 1}: {e}")
            out.append((0x2C + 4 * i, f(self.rgb(self.colors[i]))))
        return [(a, b) for a, b in out if self.flash[a:a + len(b)] != b]

    # ---- actions
    def load(self):
        self.job(lambda m: None, "Settings read from the mouse.", "Reading the mouse…")

    def apply(self):
        if self.flash is None:
            self.say("Read the mouse first.", ok=False); return
        try:
            changes = self.edits()
        except (ValueError, tk.TclError) as e:
            self.say(str(e), ok=False); return
        if not changes:
            self.say("Nothing changed."); return
        if not self.backed_up:
            save_backup(self.flash, "auto"); self.backed_up = True

        def work(m):
            for a, b in changes:
                m.write(a, b)
            return len(changes)
        self.job(work, lambda n: f"Saved {n} change{'s' if n != 1 else ''} to the mouse (each one read back and checked).",
                 "Saving to the mouse…")

    def backup_now(self):
        if self.flash is None:
            self.say("Read the mouse first.", ok=False); return
        self.say("Backup saved: " + save_backup(self.flash))

    def restore(self):
        path = filedialog.askopenfilename(parent=self.root, initialdir=BACKUP_DIR, title="Restore which backup?",
                                          filetypes=[("Mouse backups", "*.json")])
        if not path:
            return
        try:
            img = compx.load_backup(path)
        except (OSError, ValueError, KeyError) as e:
            self.say(f"Couldn't read that backup: {e}", ok=False); return
        if compx.decode(img)["bad_checksums"]:
            self.say("That backup looks damaged, so I didn't restore it.", ok=False); return
        if not messagebox.askyesno(APP_NAME, f"Overwrite the mouse's settings with\n{os.path.basename(path)}?", parent=self.root):
            return
        self.job(lambda m: m.restore(img), "Backup restored to the mouse.", "Restoring…")


class App:
    def __init__(self, root, minimized):
        self.root = root
        self.cfg = load_cfg()
        self.remap = Remapper()
        root.title(APP_NAME)
        root.minsize(640, 0)
        try:
            root.iconbitmap(default="")
        except tk.TclError:
            pass
        style = ttk.Style()
        if "vista" in style.theme_names():
            style.theme_use("vista")
        style.configure("Bad.TEntry", foreground="#b00020")
        style.configure("Head.TLabel", font=("Segoe UI Semibold", 13))
        style.configure("Muted.TLabel", foreground="#555")

        outer = ttk.Frame(root, padding=14)
        outer.pack(fill="both", expand=True)

        top = ttk.Frame(outer)
        top.pack(fill="x")
        ttk.Label(top, text="M817 PRO Helper", style="Head.TLabel").pack(side="left")
        self.status = ttk.Label(top, text="Checking mouse…", style="Muted.TLabel")
        self.status.pack(side="right")

        nb = ttk.Notebook(outer)
        nb.pack(fill="both", expand=True, pady=(12, 0))
        tab_btn = ttk.Frame(nb, padding=8)
        tab_ptr = ttk.Frame(nb, padding=8)
        tab_mouse = ttk.Frame(nb, padding=8)
        nb.add(tab_mouse, text="On the mouse")
        nb.add(tab_btn, text="Buttons")
        nb.add(tab_ptr, text="Pointer")
        self.onboard = OnboardTab(root, tab_mouse)

        # Buttons ---------------------------------------------------------
        bf = ttk.LabelFrame(tab_btn, text="Button remapping (Windows side)", padding=10)
        bf.pack(fill="x")
        self.enabled = tk.BooleanVar(value=self.cfg.get("enabled", True))
        ttk.Checkbutton(bf, text="Remapping on", variable=self.enabled,
                        command=self._apply_enabled).grid(row=0, column=0, sticky="w", columnspan=4)
        self.rows = {}
        mapping = {**DEFAULT_MAP, **self.cfg.get("mapping", {})}
        for r, btn in enumerate(("middle", "back", "forward"), start=1):
            ttk.Label(bf, text=BUTTON_NAMES[btn]).grid(row=r, column=0, sticky="w", padx=(0, 10), pady=4)
            var = tk.StringVar(value=mapping[btn])
            preset = ttk.Combobox(bf, state="readonly", width=24, values=[p[0] for p in PRESETS])
            preset.grid(row=r, column=1, sticky="w", pady=4)
            entry = ttk.Entry(bf, textvariable=var, width=34)
            entry.grid(row=r, column=2, sticky="we", padx=8, pady=4)
            ttk.Button(bf, text="Test", width=6,
                       command=lambda b=btn: self._test(b)).grid(row=r, column=3, pady=4)
            preset.bind("<<ComboboxSelected>>", lambda e, b=btn: self._preset_chosen(b))
            var.trace_add("write", lambda *a, b=btn: self._action_changed(b))
            self.rows[btn] = (var, preset, entry)
            self._sync_preset(btn)
        bf.columnconfigure(2, weight=1)
        ttk.Label(bf, text=HELP, wraplength=600, style="Muted.TLabel",
                  justify="left").grid(row=4, column=0, columnspan=4, sticky="w", pady=(6, 0))
        self.msg = ttk.Label(bf, text="", foreground="#b00020", wraplength=600)
        self.msg.grid(row=5, column=0, columnspan=4, sticky="w")
        self.last = ttk.Label(bf, text="Last button pressed: —", style="Muted.TLabel")
        self.last.grid(row=6, column=0, columnspan=4, sticky="w", pady=(4, 0))

        # Pointer ---------------------------------------------------------
        pf = ttk.LabelFrame(tab_ptr, text="Pointer (Windows settings)", padding=10)
        pf.pack(fill="x")
        cur = get_pointer_settings()
        self.speed = tk.IntVar(value=cur["speed"])
        self.precision = tk.BooleanVar(value=cur["precision"])
        self.scroll = tk.IntVar(value=cur["scroll"])
        self.dclick = tk.IntVar(value=cur["dclick"])
        self.swap = tk.BooleanVar(value=cur["swap"])
        self._slider(pf, 0, "Pointer speed", self.speed, 1, 20, "")
        self._slider(pf, 1, "Double-click speed", self.dclick, 200, 900, " ms")
        ttk.Label(pf, text="Scroll lines per notch").grid(row=2, column=0, sticky="w", pady=4)
        ttk.Spinbox(pf, from_=1, to=30, textvariable=self.scroll, width=5).grid(row=2, column=1, sticky="w")
        ttk.Checkbutton(pf, text="Enhance pointer precision (acceleration)",
                        variable=self.precision).grid(row=3, column=0, columnspan=3, sticky="w", pady=2)
        ttk.Checkbutton(pf, text="Left-handed (swap left and right buttons)",
                        variable=self.swap).grid(row=4, column=0, columnspan=3, sticky="w", pady=2)
        pb = ttk.Frame(pf)
        pb.grid(row=5, column=0, columnspan=3, sticky="w", pady=(8, 0))
        ttk.Button(pb, text="Apply", command=self._apply_pointer).pack(side="left")
        ttk.Button(pb, text="Windows defaults", command=self._pointer_defaults).pack(side="left", padx=8)
        pf.columnconfigure(1, weight=1)

        # Footer ----------------------------------------------------------
        ff = ttk.Frame(outer)
        ff.pack(fill="x", pady=(12, 0))
        self.startup = tk.BooleanVar(value=get_startup())
        if self.startup.get():          # keep the startup entry pointing at the current exe
            try:
                set_startup(True)
            except OSError:
                pass
        ttk.Checkbutton(ff, text="Start with Windows (minimized)", variable=self.startup,
                        command=self._apply_startup).pack(side="left")
        ttk.Label(outer, text="\"On the mouse\" settings are saved in the mouse and work everywhere, even with "
                              "this app closed. Button remapping only works while this app is running.",
                  wraplength=620, style="Muted.TLabel", justify="left").pack(fill="x", pady=(10, 0))

        for btn in self.rows:
            self._action_changed(btn, save=False)
        self._apply_enabled(save=False)
        self.tray_q = queue.Queue()
        self.tray = Tray(lambda: self.tray_q.put("open"), lambda: self.tray_q.put("exit"))
        root.protocol("WM_DELETE_WINDOW", self._hide)
        if minimized:
            root.withdraw()
        self._poll()
        self._check_mouse()

    # helpers ---------------------------------------------------------------
    def _slider(self, parent, row, label, var, lo, hi, unit):
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=4)
        val = ttk.Label(parent, width=7)
        val.grid(row=row, column=2, sticky="e")
        def upd(*_):
            var.set(int(float(var.get())))
            val.config(text=f"{var.get()}{unit}")
        ttk.Scale(parent, from_=lo, to=hi, variable=var, command=upd).grid(
            row=row, column=1, sticky="we", padx=8)
        upd()

    def _sync_preset(self, btn):
        var, preset, _ = self.rows[btn]
        text = var.get().strip().lower()
        for label, act in PRESETS:
            if act is not None and act == text:
                preset.set(label)
                return
        preset.set("Custom…")

    def _preset_chosen(self, btn):
        var, preset, entry = self.rows[btn]
        act = dict(PRESETS).get(preset.get())
        if act is None:
            entry.focus_set()
            entry.select_range(0, "end")
        else:
            var.set(act)

    def _action_changed(self, btn, save=True):
        var, _, entry = self.rows[btn]
        try:
            self.remap.actions[btn] = parse_action(var.get())
            entry.configure(style="TEntry")
            self.msg.config(text="")
            if save:
                self._save()
        except ValueError as e:
            entry.configure(style="Bad.TEntry")
            self.msg.config(text=f"{BUTTON_NAMES[btn]}: {e}")
        self._sync_preset(btn)

    def _apply_enabled(self, save=True):
        self.remap.enabled = self.enabled.get()
        if save:
            self._save()

    def _save(self):
        self.cfg["enabled"] = self.enabled.get()
        self.cfg["mapping"] = {b: r[0].get() for b, r in self.rows.items()}
        try:
            save_cfg(self.cfg)
        except OSError as e:
            self.msg.config(text=f"Couldn't save settings: {e}")

    def _test(self, btn):
        act = self.remap.actions.get(btn)
        if act in (None, "default", "disabled"):
            self.msg.config(text="That button is set to default/disabled, so there's nothing to test.")
            return
        self.msg.config(text="Running the action in 3 seconds — click into the window you want to test it in.")
        def go():
            time.sleep(3)
            run_steps(act)
            self.root.after(0, lambda: self.msg.config(text="Test done."))
        threading.Thread(target=go, daemon=True).start()

    def _apply_pointer(self):
        s = {"speed": self.speed.get(), "precision": self.precision.get(), "scroll": self.scroll.get(),
             "dclick": self.dclick.get(), "swap": self.swap.get()}
        try:
            s["scroll"] = max(1, min(30, int(s["scroll"])))
        except (ValueError, tk.TclError):
            s["scroll"] = 3
        set_pointer_settings(s)
        self.msg.config(text="Pointer settings applied.", foreground="#1b5e20")
        self.root.after(2500, lambda: self.msg.config(text="", foreground="#b00020"))

    def _pointer_defaults(self):
        for k, v in WINDOWS_DEFAULTS.items():
            getattr(self, {"speed": "speed", "precision": "precision", "scroll": "scroll",
                           "dclick": "dclick", "swap": "swap"}[k]).set(v)
        self._apply_pointer()

    def _apply_startup(self):
        try:
            set_startup(self.startup.get())
        except OSError as e:
            messagebox.showerror(APP_NAME, f"Couldn't change the startup setting:\n{e}")
            self.startup.set(get_startup())

    def _hide(self):
        self.root.withdraw()
        if not self.cfg.get("tray_hint_shown"):
            self.tray.balloon(APP_NAME, "Still running in the tray. Right-click the battery icon to exit.")
            self.cfg["tray_hint_shown"] = True
            self._save()

    def _show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _poll(self):
        while not self.tray_q.empty():
            cmd = self.tray_q.get_nowait()
            if cmd == "open":
                self._show()
            elif cmd == "exit":
                self._quit()
                return
        if self.remap.last_button:
            self.last.config(text=f"Last button pressed: {BUTTON_NAMES[self.remap.last_button]}")
        if self.remap.last_error:
            self.msg.config(text=self.remap.last_error)
            self.remap.last_error = None
        self.root.after(150, self._poll)

    def _check_mouse(self):
        try:
            modes = mouse_connection()
        except Exception:
            modes = []
        self.status.config(text=("M817 PRO connected: " + ", ".join(modes)) if modes
                           else "M817 PRO not detected (other mice still get remapped)")
        self.root.after(3000, self._check_mouse)

    def _quit(self):
        self.tray.stop()
        self.remap.stop()
        self.root.destroy()


def main():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        pass
    # single instance
    kernel32.CreateMutexW(None, False, "Local\\M817ProHelperMutex")
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        ctypes.windll.user32.MessageBoxW(None, "M817 PRO Helper is already running.", APP_NAME, 0x40)
        return
    root = tk.Tk()
    App(root, "--minimized" in sys.argv)
    root.mainloop()


if __name__ == "__main__":
    main()
