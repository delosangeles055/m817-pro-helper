"""Build "M817 PRO Helper.exe": a renamed copy of pythonw.exe so Task Manager shows the app's own name.

Copies pythonw.exe + its DLLs from the installed Python into this folder, writes pyvenv.cfg so it
uses that Python's standard library, and rewrites the copy's version info (the name Task Manager shows).
Re-run this after upgrading Python to a new version:   py -3 make_exe.py
"""
import ctypes, ctypes.wintypes as wt, os, shutil, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "M817 PRO Helper"
EXE = os.path.join(HERE, NAME + ".exe")
base = getattr(sys, "_base_executable", sys.executable)
PYHOME = os.path.dirname(base)
DLLS = ["python3.dll", f"python{sys.version_info[0]}{sys.version_info[1]}.dll", "vcruntime140.dll", "vcruntime140_1.dll"]


def block(key, value=b"", wtype=1, value_len=None, children=b""):
    """One VS_VERSIONINFO-style node: wLength, wValueLength, wType, key, pad, value, pad, children."""
    k = (key + "\0").encode("utf-16-le")
    head = 6 + len(k)
    pad1 = b"\0" * ((4 - head % 4) % 4)
    body = k + pad1 + value
    pad2 = b"\0" * ((4 - (6 + len(body)) % 4) % 4) if children else b""
    body += pad2 + children
    if value_len is None:
        value_len = len(value) // 2 if wtype == 1 else len(value)
    data = struct.pack("<HHH", 6 + len(body), value_len, wtype) + body
    return data + b"\0" * ((4 - len(data) % 4) % 4)


def version_resource(strings, ver=(1, 0, 0, 0)):
    ms, ls = (ver[0] << 16) | ver[1], (ver[2] << 16) | ver[3]
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x00010000, ms, ls, ms, ls, 0x3F, 0, 0x40004, 1, 0, 0, 0)
    entries = b"".join(block(k, (v + "\0").encode("utf-16-le")) for k, v in strings.items())
    table = block("040904B0", children=entries, value_len=0)
    sfi = block("StringFileInfo", children=table, value_len=0)
    var = block("Translation", struct.pack("<HH", 0x0409, 0x04B0), wtype=0)
    vfi = block("VarFileInfo", children=var, value_len=0)
    return block("VS_VERSION_INFO", fixed, wtype=0, children=sfi + vfi)


def existing_version_langs(path):
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.LoadLibraryExW.restype = ctypes.c_void_p
    k32.LoadLibraryExW.argtypes = (wt.LPCWSTR, wt.HANDLE, wt.DWORD)
    langs = []
    CB = ctypes.WINFUNCTYPE(wt.BOOL, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.WORD, ctypes.c_void_p)
    cb = CB(lambda h, t, n, lang, p: langs.append(lang) or True)
    h = k32.LoadLibraryExW(path, None, 0x2)   # LOAD_LIBRARY_AS_DATAFILE
    k32.EnumResourceLanguagesW.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, CB, ctypes.c_void_p)
    k32.EnumResourceLanguagesW(h, ctypes.c_void_p(16), ctypes.c_void_p(1), cb, None)
    k32.FreeLibrary.argtypes = (ctypes.c_void_p,)
    k32.FreeLibrary(h)
    return langs


def set_version_info(path, strings):
    langs = existing_version_langs(path)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.BeginUpdateResourceW.restype = ctypes.c_void_p
    k32.BeginUpdateResourceW.argtypes = (wt.LPCWSTR, wt.BOOL)
    k32.UpdateResourceW.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.WORD, ctypes.c_void_p, wt.DWORD)
    k32.EndUpdateResourceW.argtypes = (ctypes.c_void_p, wt.BOOL)
    h = k32.BeginUpdateResourceW(path, False)
    if not h:
        raise OSError(ctypes.get_last_error(), "BeginUpdateResource failed")
    for lang in langs:   # remove the old "Python" version info
        k32.UpdateResourceW(h, ctypes.c_void_p(16), ctypes.c_void_p(1), lang, None, 0)
    data = version_resource(strings)
    buf = ctypes.create_string_buffer(data, len(data))
    if not k32.UpdateResourceW(h, ctypes.c_void_p(16), ctypes.c_void_p(1), 0x0409, buf, len(data)):
        raise OSError(ctypes.get_last_error(), "UpdateResource failed")
    if not k32.EndUpdateResourceW(h, False):
        raise OSError(ctypes.get_last_error(), "EndUpdateResource failed")


def _res_entries(path, rtype):
    """(name, lang) of every resource of one type; name is an int id or a string."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.LoadLibraryExW.restype = ctypes.c_void_p
    k32.LoadLibraryExW.argtypes = (wt.LPCWSTR, wt.HANDLE, wt.DWORD)
    NAMECB = ctypes.WINFUNCTYPE(wt.BOOL, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p)
    LANGCB = ctypes.WINFUNCTYPE(wt.BOOL, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.WORD, ctypes.c_void_p)
    k32.EnumResourceNamesW.argtypes = (ctypes.c_void_p, ctypes.c_void_p, NAMECB, ctypes.c_void_p)
    k32.EnumResourceLanguagesW.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, LANGCB, ctypes.c_void_p)
    k32.FreeLibrary.argtypes = (ctypes.c_void_p,)
    names, out = [], []
    ncb = NAMECB(lambda h, t, n, p: names.append(n if n < 0x10000 else ctypes.wstring_at(n)) or True)
    h = k32.LoadLibraryExW(path, None, 0x2)
    k32.EnumResourceNamesW(h, ctypes.c_void_p(rtype), ncb, None)
    for n in names:
        langs = []
        lcb = LANGCB(lambda h_, t, n_, lang, p: langs.append(lang) or True)
        k32.EnumResourceLanguagesW(h, ctypes.c_void_p(rtype),
                                   ctypes.c_void_p(n) if isinstance(n, int) else ctypes.c_wchar_p(n), lcb, None)
        out += [(n, l) for l in langs]
    k32.FreeLibrary(h)
    return out


def set_icon(path, ico_path):
    """Replace the exe's icons (Python's) with the ones in an .ico file."""
    data = open(ico_path, "rb").read()
    _, _, count = struct.unpack_from("<HHH", data, 0)
    entries = [struct.unpack_from("<BBBBHHII", data, 6 + 16 * i) for i in range(count)]
    old_groups, old_icons = _res_entries(path, 14), _res_entries(path, 3)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.BeginUpdateResourceW.restype = ctypes.c_void_p
    k32.BeginUpdateResourceW.argtypes = (wt.LPCWSTR, wt.BOOL)
    k32.UpdateResourceW.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wt.WORD, ctypes.c_void_p, wt.DWORD)
    k32.EndUpdateResourceW.argtypes = (ctypes.c_void_p, wt.BOOL)
    h = k32.BeginUpdateResourceW(path, False)
    if not h:
        raise OSError(ctypes.get_last_error(), "BeginUpdateResource failed")
    name = lambda n: ctypes.c_void_p(n) if isinstance(n, int) else ctypes.c_wchar_p(n)
    for rtype, items in ((14, old_groups), (3, old_icons)):
        for n, lang in items:
            k32.UpdateResourceW(h, ctypes.c_void_p(rtype), name(n), lang, None, 0)
    group = struct.pack("<HHH", 0, 1, count)
    for i, (w, hgt, cc, _r, planes, bpp, size, off) in enumerate(entries, start=1):
        blob = ctypes.create_string_buffer(data[off:off + size], size)
        if not k32.UpdateResourceW(h, ctypes.c_void_p(3), ctypes.c_void_p(i), 0x0409, blob, size):
            raise OSError(ctypes.get_last_error(), "UpdateResource (icon) failed")
        group += struct.pack("<BBBBHHIH", w, hgt, cc, 0, planes, bpp, size, i)
    gbuf = ctypes.create_string_buffer(group, len(group))
    if not k32.UpdateResourceW(h, ctypes.c_void_p(14), ctypes.c_void_p(1), 0x0409, gbuf, len(group)):
        raise OSError(ctypes.get_last_error(), "UpdateResource (group) failed")
    if not k32.EndUpdateResourceW(h, False):
        raise OSError(ctypes.get_last_error(), "EndUpdateResource failed")


def main():
    shutil.copy2(os.path.join(PYHOME, "pythonw.exe"), EXE)
    for d in DLLS:
        src = os.path.join(PYHOME, d)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(HERE, d))
    with open(os.path.join(HERE, "pyvenv.cfg"), "w") as f:
        f.write(f"home = {PYHOME}\ninclude-system-site-packages = false\nversion = {sys.version.split()[0]}\n")
    set_version_info(EXE, {"CompanyName": NAME, "FileDescription": NAME, "FileVersion": "1.0.0.0",
                           "InternalName": NAME, "OriginalFilename": NAME + ".exe",
                           "ProductName": NAME, "ProductVersion": "1.0.0.0",
                           "LegalCopyright": "Python runtime (c) Python Software Foundation"})
    sys.path.insert(0, HERE)
    import ui
    ico = os.path.join(HERE, "app.ico")
    ui.write_ico(ico)
    set_icon(EXE, ico)
    print("built", EXE)


if __name__ == "__main__":
    main()
