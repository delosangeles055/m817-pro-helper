"""CompX (VID 3554) onboard-memory access for the KLYAMOOR / Redragon M817 PRO.

Protocol: 17-byte report 0x08 on the FF02/usage-2 HID channel.
  [0]=0x08 [1]=cmd [2]=0 [3:5]=addr (big endian) [5]=len [6:16]=payload [16]=checksum
  checksum = (0x55 - sum(bytes 0..15)) & 0xFF
Every flash field is its value bytes followed by a field checksum computed the same way.

DPI encoding (fitted to this mouse; box lists 1000/2000/4000/8000/16000/24000):
  stages 1-4 store 23/47/94/188  ->  raw = round(dpi * 3 / 128)   (exact for all four)
  stages 5-6 store 0x28D / 0x38D  ->  16000 / 24000 (high range, formula unknown)
  So writable DPI: 50..10880 in the linear range, plus exactly 16000 and 24000.
"""
import ctypes, ctypes.wintypes as wt, json, threading, time

LOCK = threading.Lock()   # hold while using a Mouse so two threads don't mix replies

PIDS = ("F511", "F5D5")            # wired cable, 2.4G receiver
CMD_ONLINE, CMD_BATTERY, CMD_WRITE, CMD_READ, CMD_VERSION = 0x03, 0x04, 0x07, 0x08, 0x12
FLASH_SIZE = 0x100

POLLING = {125: 0x08, 250: 0x04, 500: 0x02, 1000: 0x01, 2000: 0x10, 4000: 0x20, 8000: 0x40}
POLLING_INV = {v: k for k, v in POLLING.items()}
HIGH_DPI = {16000: 0x28D, 24000: 0x38D}
HIGH_DPI_INV = {v: k for k, v in HIGH_DPI.items()}
LINEAR_MAX_DPI = 10880              # raw 255

# addr: (name, value length)
SINGLE = {0x00: "polling", 0x02: "stages", 0x04: "active_stage", 0x08: "lod",
          0x4C: "dpi_led_mode", 0x4E: "dpi_led_brightness", 0x50: "dpi_led_speed", 0x52: "dpi_led_enable",
          0xA7: "light_enable", 0xA9: "debounce", 0xAB: "motion_sync", 0xAD: "sleep",
          0xAF: "ripple", 0xB1: "angle_snap", 0xB3: "sensor_flag", 0xB5: "moving_off",
          0xB7: "perf_time", 0xB9: "sensor_mode"}
NAME_ADDR = {v: k for k, v in SINGLE.items()}


def csum(bs):
    return (0x55 - sum(bs)) & 0xFF


def field(value_bytes):
    b = bytes(value_bytes)
    return b + bytes([csum(b)])


# ---------- DPI ----------
def dpi_to_raw(dpi):
    if dpi in HIGH_DPI:
        return HIGH_DPI[dpi]
    if not 50 <= dpi <= LINEAR_MAX_DPI:
        raise ValueError(f"DPI {dpi} not supported (50-{LINEAR_MAX_DPI}, 16000 or 24000)")
    return max(1, round(dpi * 3 / 128))


def raw_to_dpi(raw):
    if raw in HIGH_DPI_INV:
        return HIGH_DPI_INV[raw]
    if raw <= 0xFF:
        return int(round(raw * 128 / 3 / 50) * 50)
    return None                     # unknown high-range value


def dpi_field(dpi):
    r = dpi_to_raw(dpi)
    return field([r & 0xFF, r & 0xFF, ((r >> 8) << 4) | (r >> 8)])


def dpi_raw_from_field(b):
    return b[0] | ((b[2] & 0x0F) << 8)


# ---------- decode a whole flash image ----------
def decode(flash):
    s = {"bad_checksums": []}

    def chk(addr, n):
        if csum(flash[addr:addr + n]) != flash[addr + n]:
            s["bad_checksums"].append(f"{addr:02X}")

    for addr, name in SINGLE.items():
        chk(addr, 1)
        s[name] = flash[addr]
    s["polling_hz"] = POLLING_INV.get(s["polling"])
    s["lod_mm"] = 1 if s["lod"] == 0 else 2
    s["dpi"], s["dpi_raw"], s["stage_colors"] = [], [], []
    for i in range(8):
        a = 0x0C + 4 * i
        chk(a, 3)
        raw = dpi_raw_from_field(flash[a:a + 3])
        s["dpi_raw"].append(raw)
        s["dpi"].append(raw_to_dpi(raw))
        a = 0x2C + 4 * i
        chk(a, 3)
        s["stage_colors"].append("#%02X%02X%02X" % tuple(flash[a:a + 3]))
    s["buttons"] = []
    for i in range(16):
        a = 0x60 + 4 * i
        chk(a, 3)
        s["buttons"].append(tuple(flash[a:a + 3]))
    chk(0xA0, 6)
    m, r, g, b, sp, br = flash[0xA0:0xA6]
    s["light"] = {"mode": m, "color": "#%02X%02X%02X" % (r, g, b), "speed": sp, "brightness": br}
    return s


def load_backup(path):
    with open(path) as f:
        d = json.load(f)
    flat = bytearray(FLASH_SIZE)
    for a, hx in d["flash"].items():
        if hx:
            chunk = bytes.fromhex(hx)
            flat[int(a, 16):int(a, 16) + len(chunk)] = chunk
    return bytes(flat)


# ---------- HID transport ----------
k32 = ctypes.WinDLL("kernel32", use_last_error=True)
hid = ctypes.WinDLL("hid")
k32.CreateFileW.restype = wt.HANDLE
k32.CreateFileW.argtypes = (wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.c_void_p, wt.DWORD, wt.DWORD, wt.HANDLE)
k32.CreateEventW.restype = wt.HANDLE
INVALID = wt.HANDLE(-1).value


class HIDP_CAPS(ctypes.Structure):
    _fields_ = [("Usage", wt.USHORT), ("UsagePage", wt.USHORT), ("InputReportByteLength", wt.USHORT),
                ("OutputReportByteLength", wt.USHORT), ("FeatureReportByteLength", wt.USHORT),
                ("Reserved", wt.USHORT * 17), ("rest", wt.USHORT * 10)]


class OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_size_t), ("InternalHigh", ctypes.c_size_t),
                ("Offset", wt.DWORD), ("OffsetHigh", wt.DWORD), ("hEvent", wt.HANDLE)]


_cache = []


def _instances(refresh=False):
    if _cache and not refresh:
        return list(_cache)
    _cache[:] = _enumerate()
    return list(_cache)


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD), ("Data4", ctypes.c_ubyte * 8)]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("InterfaceClassGuid", GUID), ("Flags", wt.DWORD),
                ("Reserved", ctypes.c_size_t)]


setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
hid.HidD_GetHidGuid.argtypes = (ctypes.POINTER(GUID),)
hid.HidD_GetHidGuid.restype = None
setupapi.SetupDiGetClassDevsW.argtypes = (ctypes.POINTER(GUID), wt.LPCWSTR, wt.HWND, wt.DWORD)
setupapi.SetupDiGetClassDevsW.restype = ctypes.c_void_p
setupapi.SetupDiEnumDeviceInterfaces.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(GUID), wt.DWORD,
                                                 ctypes.POINTER(SP_DEVICE_INTERFACE_DATA))
setupapi.SetupDiEnumDeviceInterfaces.restype = wt.BOOL
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = (ctypes.c_void_p, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
                                                      ctypes.c_void_p, wt.DWORD, ctypes.POINTER(wt.DWORD),
                                                      ctypes.c_void_p)
setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wt.BOOL
setupapi.SetupDiDestroyDeviceInfoList.argtypes = (ctypes.c_void_p,)
setupapi.SetupDiDestroyDeviceInfoList.restype = wt.BOOL
DIGCF_PRESENT, DIGCF_DEVICEINTERFACE = 0x02, 0x10
# SP_DEVICE_INTERFACE_DETAIL_DATA_W is a DWORD cbSize followed by the path. Windows checks cbSize
# against the packed struct size: 8 on 64-bit Python, 6 on 32-bit.
DETAIL_CBSIZE = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6


def _enumerate():
    """Device paths of present M817 PRO HID interfaces, straight from SetupAPI (no PowerShell)."""
    guid = GUID()
    hid.HidD_GetHidGuid(ctypes.byref(guid))
    info = setupapi.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if info in (None, INVALID):
        return []
    want = tuple(f"vid_3554&pid_{p.lower()}" for p in PIDS)
    paths = []
    try:
        i = 0
        while True:
            ifd = SP_DEVICE_INTERFACE_DATA(cbSize=ctypes.sizeof(SP_DEVICE_INTERFACE_DATA))
            if not setupapi.SetupDiEnumDeviceInterfaces(info, None, ctypes.byref(guid), i, ctypes.byref(ifd)):
                break                                        # ERROR_NO_MORE_ITEMS
            i += 1
            need = wt.DWORD()
            setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(ifd), None, 0, ctypes.byref(need), None)
            if need.value < 6:
                continue
            buf = ctypes.create_string_buffer(need.value + 2)
            ctypes.cast(buf, ctypes.POINTER(wt.DWORD))[0] = DETAIL_CBSIZE
            if not setupapi.SetupDiGetDeviceInterfaceDetailW(info, ctypes.byref(ifd), buf, need, None, None):
                continue
            path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
            if any(w in path.lower() for w in want):
                paths.append(path)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(info)
    # prefer the cable (F511) when both are present
    return sorted(paths, key=lambda p: "pid_f511" not in p.lower())


class Mouse:
    def __init__(self):
        self.h = None
        for refresh in (False, True):
            for p in _instances(refresh):
                h = k32.CreateFileW(p, 0xC0000000, 3, None, 3, 0x40000000, None)
                if h in (None, INVALID):
                    continue
                pp, caps = ctypes.c_void_p(), HIDP_CAPS()
                if hid.HidD_GetPreparsedData(h, ctypes.byref(pp)):
                    hid.HidP_GetCaps(pp, ctypes.byref(caps))
                    hid.HidD_FreePreparsedData(pp)
                if caps.UsagePage == 0xFF02 and caps.Usage == 2 and caps.OutputReportByteLength == 17:
                    self.h, self.path = h, p
                    self.link = "wired" if "PID_F511" in p.upper() else "2.4G receiver"
                    break
                k32.CloseHandle(h)
            if self.h:
                break
        if not self.h:
            raise OSError("M817 PRO settings channel not found (is the mouse or receiver plugged in?)")
        self.ev = k32.CreateEventW(None, True, False, None)

    def close(self):
        if self.h:
            k32.CloseHandle(self.h); k32.CloseHandle(self.ev); self.h = None

    def _io(self, fn, buf, timeout_ms):
        ov = OVERLAPPED(); ov.hEvent = self.ev
        k32.ResetEvent(self.ev)
        n = wt.DWORD()
        if not fn(self.h, buf, len(buf), ctypes.byref(n), ctypes.byref(ov)) and ctypes.get_last_error() != 997:
            raise OSError(ctypes.get_last_error())
        if k32.WaitForSingleObject(self.ev, timeout_ms) != 0:
            k32.CancelIo(self.h)
            return None
        k32.GetOverlappedResult(self.h, ctypes.byref(ov), ctypes.byref(n), False)
        return bytes(buf[:n.value])

    def cmd(self, c, addr=0, length=0, payload=b"", tries=3):
        f = bytearray(17)
        f[0], f[1], f[3], f[4], f[5] = 0x08, c, (addr >> 8) & 0xFF, addr & 0xFF, length
        f[6:6 + len(payload)] = payload
        f[16] = csum(f[:16])
        for _ in range(tries):
            if self._io(k32.WriteFile, (ctypes.c_ubyte * 17)(*f), 800) is None:
                continue
            end = time.time() + 0.8
            while time.time() < end:
                r = self._io(k32.ReadFile, (ctypes.c_ubyte * 17)(), 300)
                if r and len(r) == 17 and r[0] == 0x08 and r[1] == c and (r[3] << 8 | r[4]) == addr:
                    return r
        return None

    def read(self, addr, n):
        out = bytearray()
        while n > 0:
            k = min(10, n)
            r = self.cmd(CMD_READ, addr, k)
            if r is None:
                raise OSError(f"no reply reading {addr:04X}")
            out += r[6:6 + k]; addr += k; n -= k
        return bytes(out)

    def read_flash(self):
        return self.read(0, FLASH_SIZE)

    def online(self):
        """True if the mouse itself is reachable (via the receiver it can be asleep/off)."""
        r = self.cmd(CMD_ONLINE, tries=2)
        return None if r is None else bool(r[6])

    def battery(self):
        r = self.cmd(CMD_BATTERY)
        if r is None or r[6] > 100:
            return None
        return {"percent": r[6], "charging": bool(r[7]), "mv": r[8] << 8 | r[9]}

    def write(self, addr, data):
        """Write raw bytes (field value + checksum already included), then read back and verify."""
        data = bytes(data)
        if not 1 <= len(data) <= 10 or addr + len(data) > FLASH_SIZE:
            raise ValueError("bad write range")
        if self.cmd(CMD_WRITE, addr, len(data), data) is None:
            raise OSError(f"mouse did not acknowledge write at {addr:04X}")
        time.sleep(0.05)
        back = self.read(addr, len(data))
        if back != data:
            raise OSError(f"verify failed at {addr:04X}: wrote {data.hex()} read {back.hex()}")

    # ----- high-level setters -----
    def set_single(self, name, value):
        self.write(NAME_ADDR[name], field([value & 0xFF]))

    def set_polling(self, hz):
        self.set_single("polling", POLLING[hz])

    def set_lod(self, mm):
        self.set_single("lod", 0 if mm == 1 else 1)

    def set_dpi(self, stage, dpi):          # stage 0-based
        self.write(0x0C + 4 * stage, dpi_field(dpi))

    def set_stage_color(self, stage, rgb):
        self.write(0x2C + 4 * stage, field(rgb))

    def set_light(self, mode, rgb, speed, brightness):
        self.write(0xA0, field([mode, *rgb, speed, brightness]))

    def restore(self, flash):
        """Rewrite 0x00-0xBC from a backup image, 10 bytes at a time, verifying each chunk."""
        for a in range(0, 0xBD, 10):
            n = min(10, 0xBD - a)
            if self.read(a, n) != flash[a:a + n]:
                self.write(a, flash[a:a + n])
