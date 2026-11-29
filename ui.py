"""Look and feel for M817 PRO Helper: dark ttk theme, toggle switches, the mouse preview and the app icon.

Everything is drawn with Tk itself (no images, no extra packages), so it costs almost no memory.
"""
import ctypes
import math
import os
import struct
import tkinter as tk
from tkinter import ttk

BG = "#17181c"        # window
CARD = "#1d1f24"      # preview / raised areas
FIELD = "#262830"     # inputs, buttons
FIELD_HI = "#30333c"
BORDER = "#34373f"
TEXT = "#e8e8ec"
MUTED = "#8b8d97"
ACCENT = "#7c6cf0"
ACCENT_HI = "#8f81f5"
OK = "#4ade80"
ERR = "#f87171"
FONT = ("Segoe UI", 10)
FONT_SMALL = ("Segoe UI", 9)
FONT_HEAD = ("Segoe UI Semibold", 14)
FONT_BIG = ("Segoe UI Semibold", 22)


# --------------------------------------------------------------------------
# Theme
# --------------------------------------------------------------------------
def apply_theme(root):
    root.configure(bg=BG)
    from tkinter import font as tkfont
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont"):
        tkfont.nametofont(name, root).configure(family=FONT[0], size=FONT[1])
    for k, v in (("background", FIELD), ("foreground", TEXT), ("selectBackground", ACCENT),
                 ("selectForeground", "#ffffff")):
        root.option_add(f"*TCombobox*Listbox.{k}", v)
    s = ttk.Style(root)
    s.theme_use("clam")
    s.configure(".", background=BG, foreground=TEXT, fieldbackground=FIELD, bordercolor=BORDER,
                lightcolor=FIELD, darkcolor=FIELD, troughcolor=FIELD, focuscolor=ACCENT,
                selectbackground=ACCENT, selectforeground="#ffffff", insertcolor=TEXT,
                arrowcolor=MUTED, font=FONT)
    s.map(".", foreground=[("disabled", "#5c5e66")])
    s.configure("TFrame", background=BG)
    s.configure("Card.TFrame", background=CARD)
    s.configure("TLabel", background=BG, foreground=TEXT)
    s.configure("Muted.TLabel", foreground=MUTED, font=FONT_SMALL)
    s.configure("Head.TLabel", font=FONT_HEAD)
    s.configure("Section.TLabel", foreground=MUTED, font=("Segoe UI Semibold", 9))
    s.configure("Card.TLabel", background=CARD)
    s.configure("CardMuted.TLabel", background=CARD, foreground=MUTED, font=FONT_SMALL)
    s.configure("Big.TLabel", background=CARD, font=FONT_BIG)
    s.configure("Bad.TEntry", foreground=ERR)

    s.configure("TButton", background=FIELD, foreground=TEXT, bordercolor=BORDER, lightcolor=FIELD,
                darkcolor=FIELD, padding=(12, 5), relief="flat")
    s.map("TButton", background=[("disabled", FIELD), ("pressed", BORDER), ("active", FIELD_HI)],
          lightcolor=[("active", FIELD_HI)], darkcolor=[("active", FIELD_HI)])
    s.configure("Accent.TButton", background=ACCENT, foreground="#ffffff", bordercolor=ACCENT,
                lightcolor=ACCENT, darkcolor=ACCENT)
    s.map("Accent.TButton", background=[("disabled", "#4a4380"), ("pressed", ACCENT), ("active", ACCENT_HI)],
          bordercolor=[("active", ACCENT_HI)], lightcolor=[("active", ACCENT_HI)], darkcolor=[("active", ACCENT_HI)],
          foreground=[("disabled", "#b9b3e8")])
    s.configure("Link.TButton", background=BG, bordercolor=BG, lightcolor=BG, darkcolor=BG,
                foreground=MUTED, padding=(0, 2))
    s.map("Link.TButton", background=[("active", BG)], foreground=[("active", TEXT)],
          lightcolor=[("active", BG)], darkcolor=[("active", BG)])

    for w in ("TCombobox", "TSpinbox", "TEntry"):
        s.configure(w, fieldbackground=FIELD, background=FIELD, foreground=TEXT, bordercolor=BORDER,
                    lightcolor=FIELD, darkcolor=FIELD, arrowcolor=MUTED, padding=4)
        s.map(w, fieldbackground=[("readonly", FIELD), ("disabled", BG)], bordercolor=[("focus", ACCENT)],
              lightcolor=[("focus", FIELD)], background=[("active", FIELD_HI)],
              selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", TEXT)])

    for w in ("TRadiobutton", "TCheckbutton"):
        s.configure(w, background=BG, foreground=TEXT, indicatorbackground=FIELD, indicatorforeground="#ffffff",
                    indicatorrelief="flat", indicatormargin=(0, 0, 6, 0), upperbordercolor=BORDER,
                    lowerbordercolor=BORDER)
        s.map(w, background=[("active", BG)], indicatorbackground=[("selected", ACCENT), ("active", FIELD_HI)])

    s.configure("TNotebook", background=BG, bordercolor=BG, lightcolor=BG, darkcolor=BG,
                tabmargins=(0, 0, 0, 0), padding=0)
    s.configure("TNotebook.Tab", background=BG, foreground=MUTED, bordercolor=BG, lightcolor=BG,
                darkcolor=BG, padding=(14, 6))
    s.map("TNotebook.Tab", background=[("selected", FIELD), ("active", CARD)],
          foreground=[("selected", TEXT), ("active", TEXT)],
          lightcolor=[("selected", FIELD)], bordercolor=[("selected", FIELD)])

    s.configure("Horizontal.TScale", background=ACCENT, troughcolor=FIELD, bordercolor=BG,
                lightcolor=ACCENT, darkcolor=ACCENT)
    s.map("Horizontal.TScale", background=[("active", ACCENT_HI)])
    s.configure("Vertical.TScrollbar", background=FIELD, troughcolor=BG, bordercolor=BG, arrowcolor=MUTED)
    s.configure("TSeparator", background=BORDER)


def dark_title_bar(root):
    """Ask Windows 10/11 for a dark title bar (silently does nothing on older builds)."""
    try:
        root.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        on = ctypes.c_int(1)
        for attr in (20, 19):   # DWMWA_USE_IMMERSIVE_DARK_MODE (20 on 20H1+, 19 before)
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(on), 4) == 0:
                break
    except (AttributeError, OSError):
        pass


def card(parent, title=None, **pack):
    """A bordered section. Returns the inner frame to put widgets in."""
    outer = tk.Frame(parent, bg=BG, highlightthickness=1, highlightbackground=BORDER, bd=0)
    outer.pack(**({"fill": "x", "pady": (10, 0)} | pack))
    inner = ttk.Frame(outer, padding=(14, 10, 14, 12))
    inner.pack(fill="both", expand=True)
    if title:
        ttk.Label(inner, text=title, style="Section.TLabel").pack(anchor="w", pady=(0, 6))
    return inner


# --------------------------------------------------------------------------
# Toggle switch
# --------------------------------------------------------------------------
class Toggle(ttk.Frame):
    """An on/off switch bound to a BooleanVar, with a label."""

    def __init__(self, parent, text, variable, command=None, bg=BG):
        super().__init__(parent, style="Card.TFrame" if bg == CARD else "TFrame")
        self.var, self.command, self.bg = variable, command, bg
        self.c = tk.Canvas(self, width=34, height=18, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
        self.c.pack(side="left")
        self.lbl = ttk.Label(self, text=text, style="Card.TLabel" if bg == CARD else "TLabel", cursor="hand2")
        self.lbl.pack(side="left", padx=(8, 0))
        for w in (self.c, self.lbl):
            w.bind("<Button-1>", self._click)
        variable.trace_add("write", lambda *a: self.draw())
        self.draw()

    def _click(self, _e):
        self.var.set(not self.var.get())
        if self.command:
            self.command()

    def draw(self):
        on = bool(self.var.get())
        c = self.c
        c.delete("all")
        col = ACCENT if on else "#3a3d47"
        c.create_oval(1, 1, 17, 17, fill=col, outline=col)
        c.create_oval(17, 1, 33, 17, fill=col, outline=col)
        c.create_rectangle(9, 1, 25, 17, fill=col, outline=col)
        x = 19 if on else 3
        c.create_oval(x, 3, x + 12, 15, fill="#ffffff", outline="#ffffff")


def swatch(parent, color, command, bg=BG, size=18):
    """A clickable colour dot."""
    c = tk.Canvas(parent, width=size, height=size, bg=bg, highlightthickness=0, bd=0, cursor="hand2")
    c.create_oval(2, 2, size - 2, size - 2, fill=color, outline=BORDER, tags="dot")
    c.bind("<Button-1>", lambda e: command())
    c.set = lambda col: c.itemconfig("dot", fill=col)
    return c


# --------------------------------------------------------------------------
# Mouse preview
# --------------------------------------------------------------------------
def _blend(c1, c2, t):
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def _rrect(c, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2,
           x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


class MousePreview(tk.Canvas):
    """Top view (buttons light up when pressed) and bottom view (DPI dot in the stage colour)."""
    W, H = 300, 236
    IDLE, BODY, EDGE = "#2a2c33", "#24262d", "#3d404a"

    def __init__(self, parent):
        super().__init__(parent, width=self.W, height=self.H, bg=CARD, highlightthickness=0, bd=0)
        self.parts = {}
        self._draw_top(82, 112)
        self._draw_bottom(222, 112)
        self.create_text(82, 224, text="Top", fill=MUTED, font=FONT_SMALL)
        self.create_text(222, 224, text="Bottom", fill=MUTED, font=FONT_SMALL)
        self.pressed = set()

    @staticmethod
    def _outline(cx, cy, a, b, steps=96, n=2.6):
        pts = []
        for i in range(steps):
            t = 2 * math.pi * i / steps
            co, si = math.cos(t), math.sin(t)
            x = math.copysign(abs(co) ** (2 / n), co)
            y = math.copysign(abs(si) ** (2 / n), si)
            w = a * (0.84 + 0.16 * (y + 1) / 2)          # a bit narrower at the front
            pts.append((t, cx + w * x, cy + b * y, y))
        return pts

    def _draw_top(self, cx, cy):
        a, b = 50, 96
        pts = self._outline(cx, cy, a, b)
        ys = -0.12                                   # where the main buttons end
        y_split = cy + b * ys
        top = cy - b
        # side buttons stick out on the left (thumb side)
        edge = min(p[1] for p in pts if abs(p[3]) < 0.1)
        self.parts["forward"] = _rrect(self, edge - 8, cy - 0.16 * b, edge + 6, cy + 0.04 * b, 4,
                                       fill=self.IDLE, outline=self.EDGE)
        self.parts["back"] = _rrect(self, edge - 8, cy + 0.08 * b, edge + 6, cy + 0.28 * b, 4,
                                    fill=self.IDLE, outline=self.EDGE)
        self.create_polygon([v for p in pts for v in p[1:3]], fill=self.BODY, outline=self.EDGE, width=1.5)
        left = [(cx, y_split)] + [(p[1], p[2]) for p in pts if math.pi <= p[0] <= 1.5 * math.pi and p[3] <= ys] \
            + [(cx, top + 1)]
        right = [(cx, top + 1)] + [(p[1], p[2]) for p in pts if 1.5 * math.pi <= p[0] < 2 * math.pi and p[3] <= ys] \
            + [(cx, y_split)]
        self.parts["left"] = self.create_polygon([v for p in left for v in p], fill=self.BODY, outline="")
        self.parts["right"] = self.create_polygon([v for p in right for v in p], fill=self.BODY, outline="")
        self.create_line(cx, top + 2, cx, y_split, fill=self.EDGE)
        self.create_line(cx - a * 0.86, y_split, cx + a * 0.86, y_split, fill=self.EDGE)
        self.parts["middle"] = _rrect(self, cx - 6, cy - 0.80 * b, cx + 6, cy - 0.47 * b, 6,
                                      fill="#30323a", outline="#4a4d58")
        for k in range(5):                           # wheel grip lines
            y = cy - 0.76 * b + k * 6
            self.create_line(cx - 3, y, cx + 3, y, fill="#4a4d58")

    def _draw_bottom(self, cx, cy):
        a, b = 50, 96
        pts = self._outline(cx, cy, a, b)
        self.create_polygon([v for p in pts for v in p[1:3]], fill="#202228", outline=self.EDGE, width=1.5)
        _rrect(self, cx - 26, cy - b + 10, cx + 26, cy - b + 18, 4, fill="#2c2e35", outline="")
        _rrect(self, cx - 30, cy + b - 18, cx + 30, cy + b - 10, 4, fill="#2c2e35", outline="")
        sy = cy - 8
        self.create_oval(cx - 14 + 8, sy - 14, cx + 14 + 8, sy + 14, fill="#141518", outline="#4a4d58")
        self.create_oval(cx - 5 + 8, sy - 5, cx + 5 + 8, sy + 5, fill="#2f3139", outline="")
        dx = cx - 24
        self.parts["halo"] = self.create_oval(dx - 10, sy - 10, dx + 10, sy + 10, outline=CARD, width=3)
        self.parts["dot"] = self.create_oval(dx - 5, sy - 5, dx + 5, sy + 5, fill="#555", outline="")
        self.create_text(dx, sy + 20, text="DPI", fill=MUTED, font=("Segoe UI", 8))
        _rrect(self, cx - 12, cy + 34, cx + 12, cy + 46, 3, fill="#2c2e35", outline="#3a3d47")

    def set_dot(self, color):
        self.itemconfig(self.parts["dot"], fill=color)
        self.itemconfig(self.parts["halo"], outline=_blend(CARD, color, 0.35))

    def set_pressed(self, names):
        names = set(names)
        if names == self.pressed:
            return
        self.pressed = names
        for k in ("left", "right", "middle", "back", "forward"):
            idle = self.BODY if k in ("left", "right") else self.IDLE
            if k == "middle":
                idle = "#30323a"
            self.itemconfig(self.parts[k], fill=ACCENT if k in names else idle)


# --------------------------------------------------------------------------
# App icon (purple rounded square with a white mouse), drawn in code
# --------------------------------------------------------------------------
def _in_rrect(x, y, x1, y1, x2, y2, r):
    if x < x1 or x > x2 or y < y1 or y > y2:
        return False
    cx = min(max(x, x1 + r), x2 - r)
    cy = min(max(y, y1 + r), y2 - r)
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def icon_rgba(size, ss=4):
    """Return size*size RGBA tuples (row-major, top row first)."""
    acc = (0x7C, 0x6C, 0xF0)
    out = []
    n = ss * ss
    for py in range(size):
        for px in range(size):
            bg_hits = body_hits = 0
            for sy in range(ss):
                for sx in range(ss):
                    u = (px + (sx + 0.5) / ss) / size
                    v = (py + (sy + 0.5) / ss) / size
                    if not _in_rrect(u, v, 0.0, 0.0, 1.0, 1.0, 0.22):
                        continue
                    bg_hits += 1
                    if _in_rrect(u, v, 0.30, 0.16, 0.70, 0.84, 0.20):
                        slot = (abs(u - 0.5) < 0.035 and v < 0.40) or \
                               _in_rrect(u, v, 0.455, 0.24, 0.545, 0.38, 0.045) or \
                               (abs(v - 0.43) < 0.03)
                        if not slot:
                            body_hits += 1
            a = bg_hits / n
            if not bg_hits:
                out.append((0, 0, 0, 0))
                continue
            t = body_hits / bg_hits
            rgb = tuple(round(c + (255 - c) * t) for c in acc)
            out.append((*rgb, round(a * 255)))
    return out


def write_ico(path, sizes=(16, 20, 24, 32, 40, 48, 64, 128)):
    """Write a .ico with 32-bit BMP images (works for Tk, Explorer and exe resources)."""
    images = []
    for s in sizes:
        px = icon_rgba(s)
        xor = b"".join(struct.pack("BBBB", b, g, r, a) for y in range(s - 1, -1, -1)
                       for (r, g, b, a) in px[y * s:(y + 1) * s])
        row = ((s + 31) // 32) * 4
        and_mask = b"\0" * (row * s)
        hdr = struct.pack("<IiiHHIIiiII", 40, s, s * 2, 1, 32, 0, len(xor) + len(and_mask), 0, 0, 0, 0)
        images.append((s, hdr + xor + and_mask))
    head = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for s, data in images:
        entries += struct.pack("<BBBBHHII", s if s < 256 else 0, s if s < 256 else 0, 0, 0, 1, 32, len(data), offset)
        blobs += data
        offset += len(data)
    with open(path, "wb") as f:
        f.write(head + entries + blobs)


def icon_photo(root, size, bg=BG):
    """A small PhotoImage of the icon flattened onto bg (for the header)."""
    px = icon_rgba(size)
    br, bgc, bb = (int(bg[i:i + 2], 16) for i in (1, 3, 5))
    img = tk.PhotoImage(master=root, width=size, height=size)
    rows = []
    for y in range(size):
        row = []
        for (r, g, b, a) in px[y * size:(y + 1) * size]:
            t = a / 255
            row.append("#%02x%02x%02x" % (round(br + (r - br) * t), round(bgc + (g - bgc) * t), round(bb + (b - bb) * t)))
        rows.append("{" + " ".join(row) + "}")
    img.put(" ".join(rows))
    return img


ICON_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "app.ico")


def ensure_icon():
    if not os.path.exists(ICON_PATH):
        write_ico(ICON_PATH)
    return ICON_PATH
