"""Desktop-specific presentation for Heyu reminders.

These controls are still keyboard navigable Tk widgets. They do not participate
in the timer, speech, persistence or animation state machines.
"""

import ctypes as C
import struct
import tkinter as tk
from ctypes import wintypes as W
from functools import lru_cache
from pathlib import Path
from tkinter import font as tkfont

from PIL import Image, ImageDraw, ImageFont, ImageTk

from sheets import Surface
from valley_art import (
    BRICK,
    BROWN,
    COCOA,
    LEAF,
    PAPER,
    WHITE,
    button_image,
    icon,
)

TYPEFACE = Path(__file__).resolve().parent / "fonts" / "HeyuTrialRounded-Bold.ttf"


@lru_cache(maxsize=1)
def repertoire():
    try:
        return frozenset(TYPEFACE.with_name("coverage.txt").read_text("utf8"))
    except OSError:
        return frozenset()


def supported(value):
    return all(c in repertoire() or c in "\n\t" for c in value)


@lru_cache(maxsize=1)
def family():
    # FR_PRIVATE is scoped to this process and is released by Windows on exit.
    try:
        add = C.windll.gdi32.AddFontResourceExW
        add.argtypes = [W.LPCWSTR, W.DWORD, C.c_void_p]
        add.restype = C.c_int
        if TYPEFACE.is_file() and add(str(TYPEFACE), 0x10, None):
            return "Heyu Trial Rounded"
    except (AttributeError, OSError):
        pass
    return "Microsoft YaHei UI"


@lru_cache(maxsize=12)
def round_font(px):
    # The bundled font may be smoothly rasterised even on a desktop with
    # ClearType disabled. Cache font handles only, never the user's text.
    return ImageFont.truetype(str(TYPEFACE), px * 3, layout_engine=ImageFont.Layout.BASIC)


def lettering(value, px, color, limit):
    if not value or not value.strip() or not supported(value):
        return None
    try:
        # Defer rare scripts and fallback glyphs to the native text renderer.
        value.encode("gbk")
        font = round_font(px)
        l, t, r, b = font.getbbox(value, anchor="ls")
        _, a, _, z = font.getbbox("口", anchor="ls")
        mid = round((a + z) * 0.5)
        if all(c.isascii() for c in value):
            mid = round((t + b) / 2)
        h = 2 * (max(b - mid, mid - t) + 4)
        w = r - l + 6
        pic = Image.new("RGBA", (w, h))
        ImageDraw.Draw(pic).text((3 - l, h // 2 - mid), value, anchor="ls", font=font, fill=color)
        width, height = round(w / 3), round(h / 3)
        if width > limit * 1.08:
            return None
        return pic.resize((min(width, limit), height), Image.Resampling.LANCZOS)
    except (OSError, UnicodeError, ValueError):
        return None


def caption(win):
    # Keep native caption hit targets, Alt+F4, snapping and keyboard focus.
    # Versions before Windows 11 may use the default system caption instead.
    try:
        win.update_idletasks()
        fn = C.windll.dwmapi.DwmSetWindowAttribute
        fn.argtypes = [W.HWND, W.DWORD, C.c_void_p, W.DWORD]
        hwnd = W.HWND(int(win.frame(), 0))
        for option, hexcolor in [(35, PAPER), (36, BROWN), (34, "#e0c897")]:
            color = W.DWORD(int.from_bytes(bytes.fromhex(hexcolor[1:]), "little"))
            fn(hwnd, option, C.byref(color), 4)
    except (OSError, AttributeError, ValueError, tk.TclError):
        pass


def silhouette(win, art):
    """Clip the *native* top-level window, including hit testing, to the badge.
    Use contiguous horizontal runs. Only edges and the above-card portrait vary.
    """
    mask = art.getchannel("A").point(lambda a: 255 if a >= 128 else 0)
    data = mask.tobytes()
    width, height = mask.size
    lines = []
    for y in range(height):
        row = data[y * width : (y + 1) * width]
        start = row.find(b"\xff")
        while start >= 0:
            end = row.find(b"\0", start)
            if end < 0:
                end = width
            if lines and lines[-1][0] == start and lines[-1][2:] == (end, y):
                lines[-1] = (start, lines[-1][1], end, y + 1)
            else:
                lines.append((start, y, end, y + 1))
            start = row.find(b"\xff", end)
    if not lines:
        return None
    rects = b"".join(struct.pack("<4i", *r) for r in lines)
    buf = struct.pack("<4I4i", 32, 1, len(lines), len(rects), 0, 0, width, height) + rects
    try:
        win.update_idletasks()
        gdi = C.windll.gdi32
        make = gdi.ExtCreateRegion
        make.argtypes = [C.c_void_p, W.DWORD, C.c_void_p]
        make.restype = W.HANDLE
        apply = C.windll.user32.SetWindowRgn
        apply.argtypes = [W.HWND, W.HANDLE, W.BOOL]
        apply.restype = C.c_int
        handle = W.HWND(int(win.frame(), 0))
        region = make(None, len(buf), buf)
        if region:
            if apply(handle, region, True):
                # Windows owns the region after a successful call.
                return mask
            gdi.DeleteObject(W.HANDLE(region))
    except (OSError, AttributeError, ValueError, tk.TclError):
        pass
    return None


class Valley(Surface):
    def __init__(self, owner, x, y, w, h, bg=PAPER):
        super().__init__(owner, x, y, w, h, bg)
        self.bg = bg

    def font(self, size, bold=False, text=""):
        return (
            family() if bold and supported(text) else "Microsoft YaHei UI",
            -max(10, self.n(size)),
            "bold" if bold else "normal",
        )

    def text(self, x, y, string, size=14, color=BROWN, bold=False, anchor="center"):
        return self.cv.create_text(
            self.n(x),
            self.n(y),
            text=string,
            fill=color,
            font=self.font(size, bold, string),
            anchor=anchor,
        )

    def display(self, x, y, value, size, color, width):
        img = lettering(value, self.n(size), color, self.n(width))
        if img is None:
            return self.text(x, y, value, size, color, True, "w")
        photo = ImageTk.PhotoImage(img, master=self.cv)
        self.photos.append(photo)
        return self.cv.create_image(self.n(x), self.n(y), anchor="w", image=photo)

    def mark(self, kind, x, y, size=18, color=COCOA):
        self.picture(icon(kind, max(12, self.n(size)), color), x, y)

    def background(self, img):
        photo = ImageTk.PhotoImage(img, master=self.cv)
        self.photos.append(photo)
        self.cv.create_image(0, 0, image=photo, anchor="nw")

    def button(
        self,
        key,
        x,
        y,
        w,
        h,
        label,
        command,
        *,
        style="oat",
        mark="",
        size=15,
        primary=False,
        matte=None,
        color=None,
        bold=True,
    ):
        if primary:
            style = "sun"
        color = color or {"leaf": LEAF, "rose": BRICK, "sun": "#593e21"}.get(style, COCOA)
        cv = tk.Canvas(
            self.cv, bg=matte or self.bg, bd=0, highlightthickness=0, cursor="hand2", takefocus=1
        )
        self.widget(cv, x, y, w, h)
        graphic = cv.create_image(0, 0, anchor="nw")
        # Text and icon never move when the mouse crosses the bevel.
        f = tkfont.Font(root=cv, font=self.font(size, bold))
        icon_size = self.n(min(21, size + 4))
        gap = self.n(4)
        extra = icon_size + gap if mark else 0
        caption = None
        if mark and mark != "next" and bold:
            caption = lettering(label, self.n(size), color, self.n(w - 12) - extra)
        group = (caption.width if caption else f.measure(label)) + extra
        cx = self.n(w) / 2
        cy = round(self.n(h) / 2) - max(1, self.n(1))
        photos = {}
        if mark:
            picture = ImageTk.PhotoImage(icon(mark, icon_size, color), master=cv)
            photos["icon"] = picture
            direction = -1 if mark == "next" else 1
            cv.create_image(round(cx - direction * (group - icon_size) / 2), cy, image=picture)
            cx += direction * extra / 2
        if caption:
            photos["label"] = ImageTk.PhotoImage(caption, master=cv)
            cv.create_image(round(cx), cy, image=photos["label"])
        else:
            cv.create_text(round(cx), cy, text=label, font=self.font(size, bold), fill=color)
        down = over = focus = False

        def update():
            state = "down" if down else ("hover" if over else "normal")
            k = (state, focus)
            if k not in photos:
                photos[k] = ImageTk.PhotoImage(
                    button_image(w, h, self.n(w), self.n(h), style, state, focus), master=cv
                )
            cv.itemconfigure(graphic, image=photos[k])

        def react(e):
            nonlocal down, over, focus
            if e.type == tk.EventType.FocusIn:
                focus = True
            elif e.type == tk.EventType.FocusOut:
                focus = down = False
            elif e.type == tk.EventType.Enter:
                over = True
            elif e.type == tk.EventType.Leave:
                over = down = False
            elif e.type == tk.EventType.ButtonPress:
                down = True
            update()

        def call(e):
            nonlocal down
            active = e.type == tk.EventType.KeyPress or (
                down and 0 <= e.x < self.n(w) and 0 <= e.y < self.n(h)
            )
            down = False
            update()
            if active:
                command()
            return "break"

        for event in ("<FocusIn>", "<FocusOut>", "<Enter>", "<Leave>", "<ButtonPress-1>"):
            cv.bind(event, react)
        for event in ("<Return>", "<KP_Enter>", "<space>", "<ButtonRelease-1>"):
            cv.bind(event, call)
        update()
        self.buttons[key] = cv
        return cv

    def field(self, x, y, w, h, *, value="", multiline=False, size=15):
        # Retain the editor's selection, undo, native input method and context menu.
        entry = super().field(x, y, w, h, value=value, multiline=multiline, size=size)
        outer, inner = entry.input_border
        self.cv.itemconfigure(outer, fill="#ddcda9")
        self.cv.itemconfigure(inner, fill=WHITE)
        entry.configure(bg=WHITE, fg=BROWN, selectbackground=LEAF, insertbackground=LEAF)
        entry.bind("<FocusIn>", lambda e: self.cv.itemconfigure(outer, fill=LEAF))
        entry.bind("<FocusOut>", lambda e: self.cv.itemconfigure(outer, fill="#ddcda9"))
        return entry
