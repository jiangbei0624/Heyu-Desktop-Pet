"""Keyboard-accessible Tk controls for the desktop pet's utility windows."""

import ctypes as C
import tkinter as tk
from ctypes import wintypes as W
from pathlib import Path
from tkinter import font as tkfont

from PIL import Image, ImageTk

from paper import BLUSH, INK, PAPER, RED, Drawing
from settings import clamp

MIST = "#f0ede8"
DARK = "#8e2c2a"
TEAL = "#216b70"
WHITE = "#ffffff"
ICON = Path(__file__).resolve().parent / "assets" / "heyu.ico"


class Surface(Drawing):
    def __init__(self, owner, x, y, w, h, bg=PAPER):
        self.owner = owner
        self.s = owner.s
        self.cv = tk.Canvas(owner.win, bg=bg, highlightthickness=0, borderwidth=0)
        self.cv.place(x=self.n(x), y=self.n(y), width=self.n(w), height=self.n(h))
        self.photos = []
        self.buttons = {}

    def clear(self):
        for w in self.cv.winfo_children():
            w.destroy()
        self.cv.delete("all")
        self.buttons.clear()
        self.photos.clear()

    def font(self, size, bold=False):
        return ("Microsoft YaHei UI", -max(9, self.n(size)), "bold" if bold else "normal")

    def fit(self, value, width, size=13, bold=False):
        f = tkfont.Font(root=self.cv, font=self.font(size, bold))
        flat = " ".join(value.split())
        if f.measure(flat) <= self.n(width):
            return flat
        while flat and f.measure(flat + "…") > self.n(width):
            flat = flat[:-1]
        return flat + "…"

    def picture(self, image, x, y):
        photo = ImageTk.PhotoImage(image, master=self.cv)
        self.photos.append(photo)
        self.cv.create_image(self.n(x), self.n(y), image=photo)

    def pet(self, key, x, y, width, height):
        clip = self.owner.host.ui.lib[key]
        pic = clip.read(clip.preview)
        pic.thumbnail((self.n(width), self.n(height)), Image.Resampling.LANCZOS)
        self.picture(pic, x, y)

    def widget(self, widget, x, y, w, h):
        widget.place(x=self.n(x), y=self.n(y), width=self.n(w), height=self.n(h))
        return widget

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
        fill=MIST,
        color=INK,
        hover=BLUSH,
        size=13,
        bold=False,
        primary=False,
        left=False,
    ):
        if primary:
            fill, color, hover, bold = RED, WHITE, DARK, True
        cv = tk.Canvas(
            self.cv, bg=self.cv["bg"], highlightthickness=0, bd=0, takefocus=True, cursor="hand2"
        )
        self.widget(cv, x, y, w, h)
        face = Drawing()
        face.s, face.cv = self.s, cv
        bg = face.rect(0, 0, w, h, fill, 8)
        face.text(12 if left else w / 2, h / 2, label, size, color, bold, "w" if left else "center")

        def call(event=None):
            if (
                event is None
                or event.keysym in ("Return", "space", "KP_Enter")
                or (0 <= event.x < self.n(w) and 0 <= event.y < self.n(h))
            ):
                command()
            return "break"

        cv.bind("<ButtonRelease-1>", call)
        for k in ("<space>", "<Return>", "<KP_Enter>"):
            cv.bind(k, call)
        cv.bind("<Enter>", lambda e: cv.itemconfigure(bg, fill=hover))
        cv.bind("<Leave>", lambda e: cv.itemconfigure(bg, fill=fill))
        cv.bind("<FocusIn>", lambda e: cv.itemconfigure(bg, outline=TEAL, width=max(2, self.n(2))))
        cv.bind("<FocusOut>", lambda e: cv.itemconfigure(bg, outline=""))
        self.buttons[key] = cv
        return cv

    def field(self, x, y, w, h, *, value="", multiline=False, size=14):
        frame = self.rect(x, y, w, h, "#dcd5cb", 8)
        inset = self.rect(x + 1, y + 1, w - 2, h - 2, WHITE, 7)
        opts = dict(
            font=self.font(size),
            fg=INK,
            bg=WHITE,
            bd=0,
            relief="flat",
            highlightthickness=0,
            insertbackground=RED,
            selectforeground=WHITE,
            selectbackground=RED,
            exportselection=False,
        )
        if multiline:
            entry = tk.Text(self.cv, wrap="char", undo=True, padx=0, pady=0, **opts)
            self.widget(entry, x + 11, y + 8, w - 31, h - 16)
            scroll = tk.Scrollbar(self.cv, command=entry.yview)

            def sync(a, b):
                if float(a) > 0 or float(b) < 1:
                    self.widget(scroll, x + w - 17, y + 5, 13, h - 10)
                    scroll.set(a, b)
                else:
                    scroll.place_forget()

            entry.configure(yscrollcommand=sync)
            entry.bind("<Tab>", lambda e: entry.tk_focusNext().focus_set() or "break")
            entry.bind("<Shift-Tab>", lambda e: entry.tk_focusPrev().focus_set() or "break")
        else:
            entry = tk.Entry(self.cv, **opts)
            entry.insert(0, value)
            self.widget(entry, x + 10, y + 3, w - 20, h - 6)
        entry.bind("<FocusIn>", lambda _: self.cv.itemconfigure(frame, fill=RED))
        entry.bind("<FocusOut>", lambda _: self.cv.itemconfigure(frame, fill="#dcd5cb"))

        def select_all(e):
            if multiline:
                entry.tag_add("sel", "1.0", "end-1c")
            else:
                entry.selection_range(0, "end")
            return "break"

        entry.input_border = (frame, inset)
        entry.bind("<Control-a>", select_all)
        menu = tk.Menu(entry, tearoff=False, font=self.font(13))
        for label, virt in (("剪切", "<<Cut>>"), ("复制", "<<Copy>>"), ("粘贴", "<<Paste>>")):
            menu.add_command(label=label, command=lambda v=virt: entry.event_generate(v))
        menu.add_command(label="全选", command=lambda: select_all(None))

        def popup(e):
            entry.focus_set()
            try:
                menu.tk_popup(e.x_root, e.y_root)
            finally:
                menu.grab_release()

        entry.bind("<Button-3>", popup)
        return entry


class Sheet(Drawing):
    def __init__(self, host, key, title, w, h, *, alert=False):
        self.host = host
        self.key = key
        self.alert = alert
        self.w, self.h = w, h
        p = host.ui.player
        l, t, r, b = p.layout.area
        self.s = min(p.layout.dpi, (r - l - 28) / w, (b - t - (18 if alert else 72)) / h)
        win = self.win = tk.Toplevel(host.ui.root)
        win.withdraw()
        win.title("鹤玉 · " + title)
        win.resizable(False, False)
        win.configure(bg=PAPER)
        if alert:
            win.overrideredirect(True)
            win.attributes("-topmost", True)
        else:
            win.protocol("WM_DELETE_WINDOW", self.close)
            win.bind("<Escape>", lambda e: self.close())
            try:
                win.iconbitmap(str(ICON))
            except tk.TclError:
                pass
        self.position()

    def position(self):
        p = self.host.ui.player
        l, t, r, b = p.layout.area
        w, h = self.n(self.w), self.n(self.h)
        space = round(p.layout.height * 0.53) + self.n(12)
        x = p.x - w - space
        if x < l + 10:
            x = p.x + space
        if self.alert and (self.host.ui.hidden or x + w > r):
            x = r - w - 16
        # The second utility can sit alongside the first on a wide display.
        if not self.alert:
            other = self.host.notes if self.key == "weather" else self.host.weather
            if other and other.win.winfo_ismapped():
                left = other.win.winfo_rootx()
                right = left + other.win.winfo_width()
                padding = self.n(24)
                if x < right + padding and x + w > left - padding:
                    for candidate in (left - w - padding, right + padding):
                        if l + 12 <= candidate <= r - w - 12 and (
                            candidate + w < p.x - space or candidate > p.x + space
                        ):
                            x = candidate
                            break
        offset = 0 if self.alert else self.n(39)
        x = round(clamp(l + 12, r - w - 12, x))
        y = round(clamp(t + 12, b - h - offset - 14, p.y - h - offset - 10))
        if self.alert:
            other = getattr(self.host, "voice_card" if self.key == "alert" else "alert", None)
            if other and other.win and other.win.winfo_ismapped():
                left, top = other.win.winfo_rootx(), other.win.winfo_rooty()
                right, bottom = left + other.win.winfo_width(), top + other.win.winfo_height()
                gap = self.n(12)
                if (
                    x < right + gap
                    and x + w > left - gap
                    and y < bottom + gap
                    and y + h > top - gap
                ):
                    if top - h - gap >= t + 8:
                        y = top - h - gap
                    elif bottom + h + gap <= b - 8:
                        y = bottom + gap
                    elif left - w - gap >= l + 8:
                        x = left - w - gap
                    elif right + w + gap <= r - 8:
                        x = right + gap
        self.win.geometry(f"{w}x{h}+{x}+{y}")

    def show(self, focus=None):
        self.win.update_idletasks()
        if self.alert:
            # Avoid stealing keystrokes from another application when the alarm rings.
            user = C.windll.user32
            handle = W.HWND(int(self.win.frame(), 0))
            style = user.GetWindowLongW(handle, -20)
            user.SetWindowLongW(handle, -20, style | 0x08000080)
            self.win.deiconify()
            user.SetWindowPos(handle, W.HWND(-1), 0, 0, 0, 0, 0x0053)
        else:
            self.win.deiconify()
            self.win.lift()
            if not self.host.ui.test:
                C.windll.user32.SetForegroundWindow(W.HWND(int(self.win.frame(), 0)))
                (focus or self.win).focus_force()

    def close(self):
        if self.win is None:
            return
        win, self.win = self.win, None
        if getattr(self.host, self.key, None) is self:
            setattr(self.host, self.key, None)
        win.destroy()
