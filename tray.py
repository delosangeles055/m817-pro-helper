"""System-tray battery icon for the M817 PRO (runs its own Win32 message loop on a thread)."""
import ctypes, ctypes.wintypes as wt, threading, time, winreg
import compx

u32 = ctypes.WinDLL("user32", use_last_error=True)
g32 = ctypes.WinDLL("gdi32")
sh32 = ctypes.WinDLL("shell32")
k32 = ctypes.WinDLL("kernel32")
LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
H = ctypes.c_void_p


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", H), ("hIcon", H), ("hCursor", H),
                ("hbrBackground", H), ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("hWnd", H), ("uID", wt.UINT), ("uFlags", wt.UINT),
                ("uCallbackMessage", wt.UINT), ("hIcon", H), ("szTip", wt.WCHAR * 128),
                ("dwState", wt.DWORD), ("dwStateMask", wt.DWORD), ("szInfo", wt.WCHAR * 256),
                ("uVersion", wt.UINT), ("szInfoTitle", wt.WCHAR * 64), ("dwInfoFlags", wt.DWORD),
                ("guidItem", ctypes.c_ubyte * 16), ("hBalloonIcon", H)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG), ("biPlanes", wt.WORD),
                ("biBitCount", wt.WORD), ("biCompression", wt.DWORD), ("biSizeImage", wt.DWORD),
                ("biXPelsPerMeter", wt.LONG), ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
                ("biClrImportant", wt.DWORD)]


class ICONINFO(ctypes.Structure):
    _fields_ = [("fIcon", wt.BOOL), ("xHotspot", wt.DWORD), ("yHotspot", wt.DWORD),
                ("hbmMask", H), ("hbmColor", H)]


def _sig(fn, res, *args):
    fn.restype, fn.argtypes = res, args

_sig(u32.DefWindowProcW, LRESULT, H, wt.UINT, wt.WPARAM, wt.LPARAM)
_sig(u32.CreateWindowExW, H, wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
     ctypes.c_int, ctypes.c_int, H, H, H, H)
_sig(u32.RegisterClassW, wt.ATOM, ctypes.POINTER(WNDCLASSW))
_sig(u32.PostMessageW, wt.BOOL, H, wt.UINT, wt.WPARAM, wt.LPARAM)
_sig(u32.DestroyWindow, wt.BOOL, H)
_sig(u32.CreatePopupMenu, H)
_sig(u32.AppendMenuW, wt.BOOL, H, wt.UINT, ctypes.c_size_t, wt.LPCWSTR)
_sig(u32.TrackPopupMenu, wt.BOOL, H, wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, H, H)
_sig(u32.DestroyMenu, wt.BOOL, H)
_sig(u32.SetForegroundWindow, wt.BOOL, H)
_sig(u32.CreateIconIndirect, H, ctypes.POINTER(ICONINFO))
_sig(u32.DestroyIcon, wt.BOOL, H)
_sig(u32.DrawTextW, ctypes.c_int, H, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.RECT), wt.UINT)
_sig(u32.GetMessageW, wt.BOOL, ctypes.POINTER(wt.MSG), H, wt.UINT, wt.UINT)
_sig(u32.DispatchMessageW, LRESULT, ctypes.POINTER(wt.MSG))
_sig(u32.TranslateMessage, wt.BOOL, ctypes.POINTER(wt.MSG))
_sig(u32.RegisterWindowMessageW, wt.UINT, wt.LPCWSTR)
_sig(g32.CreateCompatibleDC, H, H)
_sig(g32.CreateDIBSection, H, H, ctypes.POINTER(BITMAPINFOHEADER), wt.UINT, ctypes.POINTER(ctypes.c_void_p), H, wt.DWORD)
_sig(g32.CreateBitmap, H, ctypes.c_int, ctypes.c_int, wt.UINT, wt.UINT, ctypes.c_void_p)
_sig(g32.CreateFontW, H, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wt.DWORD,
     wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.LPCWSTR)
_sig(g32.SelectObject, H, H, H)
_sig(g32.DeleteObject, wt.BOOL, H)
_sig(g32.DeleteDC, wt.BOOL, H)
_sig(g32.SetBkMode, ctypes.c_int, H, ctypes.c_int)
_sig(g32.SetTextColor, wt.DWORD, H, wt.DWORD)
_sig(g32.GetTextExtentPoint32W, wt.BOOL, H, wt.LPCWSTR, ctypes.c_int, ctypes.POINTER(wt.SIZE))
_sig(sh32.Shell_NotifyIconW, wt.BOOL, wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW))
_sig(k32.GetModuleHandleW, H, wt.LPCWSTR)

WM_TRAY, WM_REFRESHED, WM_STOP = 0x8001, 0x8002, 0x8003
WM_DESTROY, WM_LBUTTONUP, WM_LBUTTONDBLCLK, WM_RBUTTONUP = 0x0002, 0x0202, 0x0203, 0x0205
NIM_ADD, NIM_MODIFY, NIM_DELETE = 0, 1, 2
NIF_MESSAGE, NIF_ICON, NIF_TIP, NIF_INFO = 1, 2, 4, 0x10
CMD_OPEN, CMD_REFRESH, CMD_EXIT = 1, 2, 3

GREEN, AMBER, RED, GREY = (0x4C, 0xD9, 0x64), (0xFF, 0xB0, 0x20), (0xFF, 0x45, 0x3A), (0x9A, 0x9A, 0x9A)


def light_taskbar():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as k:
            return winreg.QueryValueEx(k, "SystemUsesLightTheme")[0] == 1
    except OSError:
        return False


def make_icon(text, text_rgb, level, bar_rgb):
    """Number on top, a level bar along the bottom."""
    n = u32.GetSystemMetrics(49) or 16          # SM_CXSMICON (physical px when DPI-aware)
    bar = max(2, n // 7)
    th = n - bar - 1
    hdc = g32.CreateCompatibleDC(None)
    bmi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), n, -n, 1, 32, 0, 0, 0, 0, 0, 0)
    bits = ctypes.c_void_p()
    hbm = g32.CreateDIBSection(hdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
    old = g32.SelectObject(hdc, hbm)
    g32.SetBkMode(hdc, 1)
    g32.SetTextColor(hdc, 0xFFFFFF)
    font = orig_font = None
    for h in range(int(th * 1.4), 5, -1):
        f = g32.CreateFontW(-h, 0, 0, 0, 800, 0, 0, 0, 1, 0, 0, 4, 0, "Segoe UI")
        prev = g32.SelectObject(hdc, f)
        if orig_font is None:
            orig_font = prev
        sz = wt.SIZE()
        g32.GetTextExtentPoint32W(hdc, text, len(text), ctypes.byref(sz))
        if sz.cx <= n:
            font = f
            break
        g32.SelectObject(hdc, orig_font)   # deselect before deleting
        g32.DeleteObject(f)
    rc = wt.RECT(0, 0, n, th)
    u32.DrawTextW(hdc, text, -1, ctypes.byref(rc), 0x1 | 0x4 | 0x20 | 0x100)  # CENTER|VCENTER|SINGLELINE|NOCLIP
    g32.GdiFlush()
    px = (ctypes.c_uint32 * (n * n)).from_address(bits.value)
    r, g, b = text_rgb
    rgb = (r << 16) | (g << 8) | b
    for i in range(n * th):
        a = (px[i] >> 8) & 0xFF
        px[i] = ((a << 24) | rgb) if a else 0
    for i in range(n * th, n * (n - bar)):
        px[i] = 0
    fill = 0 if level is None else max(1, round(n * level / 100))
    br, bg, bb = bar_rgb
    for y in range(n - bar, n):
        for x in range(n):
            px[y * n + x] = (0xFF000000 | (br << 16) | (bg << 8) | bb) if x < fill else 0x70808080
    global LAST_PIXELS
    LAST_PIXELS = (n, list(px))       # kept for tests/previews
    mask = g32.CreateBitmap(n, n, 1, 1, None)
    hicon = u32.CreateIconIndirect(ctypes.byref(ICONINFO(True, 0, 0, mask, hbm)))
    g32.SelectObject(hdc, old)
    if orig_font:
        g32.SelectObject(hdc, orig_font)
    if font:
        g32.DeleteObject(font)
    g32.DeleteObject(hbm); g32.DeleteObject(mask); g32.DeleteDC(hdc)
    return hicon


class Tray:
    def __init__(self, on_open, on_exit, interval=300):  # 5 min: each check talks to the mouse
        self.on_open, self.on_exit, self.interval = on_open, on_exit, interval
        self.state, self.error = None, "Checking…"
        self.hwnd = self.hicon = None
        self._wake, self._ready = threading.Event(), threading.Event()
        self._stopping = False
        self._warned = set()
        self._proc = WNDPROC(self._wndproc)
        threading.Thread(target=self._ui, daemon=True).start()
        self._ready.wait(5)
        threading.Thread(target=self._poller, daemon=True).start()

    # ---- window / icon
    def _nid(self, flags):
        nid = NOTIFYICONDATAW()
        nid.cbSize, nid.hWnd, nid.uID, nid.uFlags = ctypes.sizeof(NOTIFYICONDATAW), self.hwnd, 1, flags
        nid.uCallbackMessage = WM_TRAY
        nid.hIcon = self.hicon
        nid.szTip = self.tip()[:127]
        return nid

    def _ui(self):
        hinst = k32.GetModuleHandleW(None)
        wc = WNDCLASSW(lpfnWndProc=self._proc, hInstance=hinst, lpszClassName="M817ProTray")
        u32.RegisterClassW(ctypes.byref(wc))
        self.hwnd = u32.CreateWindowExW(0, "M817ProTray", "M817 PRO battery", 0, 0, 0, 0, 0, None, None, hinst, None)
        self._taskbar_created = u32.RegisterWindowMessageW("TaskbarCreated")
        self.hicon = self.render()
        sh32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid(NIF_MESSAGE | NIF_ICON | NIF_TIP)))
        self._ready.set()
        msg = wt.MSG()
        while u32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            u32.TranslateMessage(ctypes.byref(msg))
            u32.DispatchMessageW(ctypes.byref(msg))

    def _wndproc(self, hwnd, msg, wp, lp):
        try:
            if msg == WM_TRAY:
                if lp in (WM_LBUTTONUP, WM_LBUTTONDBLCLK):
                    self.on_open()
                elif lp == WM_RBUTTONUP:
                    self._menu()
                return 0
            if msg == WM_REFRESHED:
                self._refresh_icon()
                return 0
            if msg == WM_STOP:
                sh32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(self._nid(0)))
                u32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                u32.PostQuitMessage(0)
                return 0
            if msg == getattr(self, "_taskbar_created", -1):   # Explorer restarted
                sh32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid(NIF_MESSAGE | NIF_ICON | NIF_TIP)))
                return 0
        except Exception:
            pass
        return u32.DefWindowProcW(hwnd, msg, wp, lp)

    def _menu(self):
        m = u32.CreatePopupMenu()
        u32.AppendMenuW(m, 0x1, 0, self.tip())                 # MF_GRAYED status line
        u32.AppendMenuW(m, 0x800, 0, None)                     # separator
        u32.AppendMenuW(m, 0, CMD_OPEN, "Open M817 PRO Helper")
        u32.AppendMenuW(m, 0, CMD_REFRESH, "Refresh battery")
        u32.AppendMenuW(m, 0x800, 0, None)
        u32.AppendMenuW(m, 0, CMD_EXIT, "Exit")
        pt = wt.POINT(); u32.GetCursorPos(ctypes.byref(pt))
        u32.SetForegroundWindow(self.hwnd)
        cmd = u32.TrackPopupMenu(m, 0x100 | 0x2, pt.x, pt.y, 0, self.hwnd, None)   # RETURNCMD|RIGHTBUTTON
        u32.PostMessageW(self.hwnd, 0, 0, 0)
        u32.DestroyMenu(m)
        if cmd == CMD_OPEN:
            self.on_open()
        elif cmd == CMD_REFRESH:
            self.refresh()
        elif cmd == CMD_EXIT:
            self.on_exit()

    def tip(self):
        s = self.state
        if not s:
            last = getattr(self, "last", None)
            extra = f" - last reading {last['percent']}% at {last['time']}" if last else ""
            return f"M817 PRO: {self.error}{extra}"
        volts = f" · {s['mv'] / 1000:.2f} V" if s.get("mv") else ""
        return f"M817 PRO: {s['percent']}%{' · charging' if s['charging'] else ''}{volts} · {s['link']}"

    def render(self):
        s = self.state
        dark_text = light_taskbar()
        if not s:
            last = getattr(self, "last", None)
            if last:   # show the last known level, greyed out
                return make_icon(str(last["percent"]), GREY, last["percent"], GREY)
            return make_icon("?", GREY, None, GREY)
        p, ch = s["percent"], s["charging"]
        text_rgb = (0x20, 0x20, 0x20) if dark_text else (0xFF, 0xFF, 0xFF)
        if ch:
            text_rgb = GREEN
        elif p <= 20:
            text_rgb = RED
        bar = GREEN if p > 50 else AMBER if p > 20 else RED
        return make_icon(str(p), text_rgb, p, bar)

    def _refresh_icon(self):
        old = self.hicon
        self.hicon = self.render()
        sh32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(self._nid(NIF_ICON | NIF_TIP)))
        if old:
            u32.DestroyIcon(old)
        s = self.state
        if s:
            p = s["percent"]
            if s["charging"] or p > 25:
                self._warned.clear()
            else:
                for lvl in (10, 20):
                    if p <= lvl and lvl not in self._warned:
                        self._warned.update(l for l in (10, 20) if l >= lvl)
                        self.balloon("M817 PRO battery low", f"Battery at {p}%. Plug in the USB-C cable to charge.", warn=True)
                        break

    def balloon(self, title, text, warn=False):
        if not self.hwnd:
            return
        nid = self._nid(NIF_INFO)
        nid.szInfoTitle, nid.szInfo, nid.dwInfoFlags = title[:63], text[:255], 2 if warn else 1
        sh32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    # ---- battery polling
    def _poller(self):
        while not self._stopping:
            # Clear before reading, so a refresh() that lands during the read triggers another one
            # instead of being wiped out.
            self._wake.clear()
            try:
                with compx.LOCK:
                    m = compx.Mouse()
                    try:
                        link = m.link
                        b = m.battery() if m.online() is not False else None
                    finally:
                        m.close()
                if b:
                    self.state = {**b, "link": link, "time": time.strftime("%H:%M")}
                    self.last = self.state
                else:
                    self.state, self.error = None, "mouse asleep or switched off"
            except Exception:
                self.state, self.error = None, "mouse not found (plug in the cable or receiver)"
            if self._stopping:
                break
            u32.PostMessageW(self.hwnd, WM_REFRESHED, 0, 0)
            self._wake.wait(self.interval)

    def refresh(self):
        self._wake.set()

    def stop(self):
        self._stopping = True
        self._wake.set()
        if self.hwnd:
            u32.PostMessageW(self.hwnd, WM_STOP, 0, 0)
