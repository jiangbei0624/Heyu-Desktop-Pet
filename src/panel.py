"""Compact right-click control panel. All thumbnails come from the active motion library."""

import ctypes as C
import tkinter as tk
from ctypes import wintypes as W
from time import perf_counter as clock

from PIL import Image, ImageTk

from paper import BLUSH, INK, PAPER, RED, SOFT, Drawing
from rebound import PROFILES
from settings import SLEEP_MINUTES, clamp


class Panel(Drawing):
    W, H = 468, 704

    def __init__(self, ui):
        self.ui = ui
        self.win = None
        self.page = 0
        self.photos = {}
        self.photo_size = 0
        self.hot = None
        self.idx = -1
        self.focus_timer = None

    def switch(self, x, y, on):
        # Draw the ends and thumb as true circles at every DPI.
        cv = self.cv
        p = self.n
        color = RED if on else "#a4a2a9"

        def dot(a, b, d, c):
            cv.create_oval(p(a), p(b), p(a + d), p(b + d), outline="", fill=c)

        cv.create_rectangle(p(x + 10), p(y), p(x + 26), p(y + 20), outline="", fill=color)
        dot(x, y, 20, color)
        dot(x + 16, y, 20, color)
        dot(x + (18 if on else 2), y + 2, 16, "#ffffff")

    def thumb(self, k):
        if k in self.photos:
            return self.photos[k]
        c = self.ui.lib[k]
        im = c.read(c.preview)
        im.thumbnail((self.n(73), self.n(67)), Image.Resampling.LANCZOS)
        self.photos[k] = ImageTk.PhotoImage(im, master=self.ui.root)
        return self.photos[k]

    def spot(self, key, x, y, w, h, action, normal=None, hover=BLUSH, r=8, close=False):
        card = self.rect(x, y, w, h, normal or PAPER, r)
        self.targets[key] = (x, y, x + w, y + h, card, normal or PAPER, hover, action, close)
        self.keys.append(key)

    def button(
        self,
        key,
        x,
        y,
        w,
        h,
        caption,
        cb,
        *,
        color=INK,
        fill=None,
        hover=BLUSH,
        close=False,
        bold=False,
        size=13,
    ):
        self.spot(key, x, y, w, h, cb, fill, hover, 8, close)
        self.text(x + w * 0.5, y + h * 0.5, caption, size, color, bold)

    def redraw(self):
        if not self.win:
            return
        ui = self.ui
        cv = self.cv
        cv.delete("all")
        self.keys = []
        self.targets = {}
        self.hot = None
        self.idx = -1
        cv.create_rectangle(0, 0, self.n(self.W) - 1, self.n(self.H) - 1, outline="#d5cdc4")
        # Folded white crane in a vermilion seal.
        self.rect(17, 15, 34, 34, RED, 10)

        def fold(coords, fill):
            cv.create_polygon([self.n(i) for i in coords], fill=fill, outline="")

        fold([20, 26, 30, 30, 39, 19, 38, 30, 47, 25, 35, 44, 31, 34], "#fff8ea")
        fold([30, 30, 35, 44, 36, 30], "#ee9281")
        self.text(61, 32, "鹤玉", 20, INK, True, "w")
        self.text(111, 34, "V3.1.10", 12, SOFT, False, "w")
        status = str(len(ui.lib.pool)) + " 个动作"
        if ui.player.in_bed:
            status = "安睡中" if ui.player.asleep else "准备入睡"
        if ui.player.key == "wake" or ui.player.wake_pending:
            status = "正在醒来"
        self.text(166, 33, "·  " + status, 12, SOFT, False, "w")
        self.button(
            "random",
            309,
            16,
            102,
            32,
            "叫醒鹤玉" if ui.player.in_sleep_sequence else "随机动作",
            ui.random_action,
            color="white",
            fill=RED,
            hover="#c4473f",
            bold=True,
            close=True,
        )
        self.button("close", 419, 16, 32, 32, "×", self.close, size=21, color=SOFT)
        for j, k in enumerate(ui.lib.pool[self.page * 15 : self.page * 15 + 15]):
            x = 16 + 88 * (j % 5)
            y = 62 + 99 * (j // 5)
            selected = ui.player.action == k or (
                ui.lib[k].after and ui.player.key == ui.lib[k].after
            )
            self.spot(
                ("clip", k),
                x,
                y,
                84,
                94,
                lambda key=k: ui.click_action(key),
                BLUSH if selected else "#f1eeea",
                "#f7d8cf",
                10,
                True,
            )
            cv.create_image(self.n(x + 42), self.n(y + 37), image=self.thumb(k))
            title = ui.lib[k].title
            if len(title) > 6:
                title = title[:5] + "…"
            self.text(
                x + 42,
                y + 80,
                title,
                12 if len(title) > 5 else 13,
                RED if selected else INK,
                bool(selected),
            )
        if len(ui.lib.pool) > 15:
            self.button("page", 240, 17, 61, 30, "换页 ›", self.next_page, color=RED)
        self.line(18, 367, 450)
        for j, (key, title) in enumerate(
            (("roam", "自动偷挪"), ("sound", "点击音效"), ("bounce", "碰撞回弹"))
        ):
            x = 16 + 148 * j
            self.spot(key, x, 376, 139, 37, lambda k=key: ui.toggle(k), PAPER, "#f1ebe6")
            on = ui.cfg.options[key]
            self.text(x + 6, 394, title, 13, INK, False, "w")
            self.switch(x + 92, 384, on)
        self.line(18, 421, 450)
        self.spot("tricks", 16, 429, 139, 37, lambda: ui.toggle("tricks"), PAPER, "#f1ebe6")
        self.text(22, 447, "待机动作", 13, INK, False, "w")
        self.switch(108, 437, ui.cfg.options["tricks"])
        self.text(170, 447, "回弹力度", 13, INK, False, "w")
        for j, (mode, profile) in enumerate(PROFILES.items()):
            selected = ui.cfg.rebound == mode
            self.button(
                ("rebound", mode),
                240 + 72 * j,
                432,
                67,
                30,
                profile.label,
                lambda value=mode: ui.set_rebound(value),
                color="white" if selected else INK,
                fill=RED if selected else "#f0ede8",
                hover="#c4473f" if selected else BLUSH,
                bold=selected,
                size=12,
            )
        self.text(22, 489, "自动入睡", 13, INK, False, "w")
        # A single row shows both the current choice and all available delays.
        for j, minutes in enumerate(SLEEP_MINUTES):
            selected = ui.cfg.sleep_minutes == minutes
            self.button(
                ("delay", minutes),
                92 + 52 * j,
                474,
                47,
                30,
                (str(minutes) + " 分" if minutes else "关"),
                lambda value=minutes: ui.set_sleep_delay(value),
                color="white" if selected else INK,
                fill=RED if selected else "#f0ede8",
                hover="#c4473f" if selected else BLUSH,
                bold=selected,
                size=12,
            )
        self.line(18, 511, 450)
        self.text(21, 540, "大小", 13, SOFT, False, "w")
        self.button("minus", 61, 524, 32, 32, "−", lambda: ui.zoom(-1), fill="#eeeae4", size=17)
        self.text(123, 540, str(ui.cfg.zoom) + "%", 13, INK, True)
        self.button("plus", 154, 524, 32, 32, "＋", lambda: ui.zoom(1), fill="#eeeae4", size=15)
        self.button("home", 230, 524, 66, 32, "归位", ui.home, fill="#eeeae4", close=True)
        if ui.tray:
            self.button(
                "hide",
                303,
                524,
                66,
                32,
                "显示" if ui.hidden else "隐藏",
                ui.toggle_visible,
                fill="#eeeae4",
                close=True,
            )
        self.button(
            "exit", 377, 524, 73, 32, "退出", ui.quit, color=RED, fill="#f8eae5", close=True
        )
        voice = ui.tools.voice
        # Keep the old Ctrl panel's weather and memo shortcuts last in tab order.
        self.spot("voice", 17, 620, 137, 39, voice.trigger, RED, "#c4473f", 9, True)
        self.text(58, 639, "语音提醒", 14, "white", True, "w")
        p = self.n
        cv.create_line(p(39), p(631), p(39), p(639), fill="white", width=p(7), capstyle="round")
        cv.create_arc(
            p(32),
            p(631),
            p(46),
            p(646),
            start=180,
            extent=180,
            style="arc",
            outline="white",
            width=p(2),
        )
        cv.create_line(p(39), p(646), p(39), p(650), fill="white", width=p(2))
        for key, x, w in [(4, 163, 57), (5, 223, 57), (0, 283, 38)]:
            chosen = voice.key == key
            self.button(
                ("voicekey", key),
                x,
                622,
                w,
                35,
                ("侧键 " + str(key)) if key else "关",
                lambda button=key: voice.set_key(button),
                fill=BLUSH if chosen else "#f0ede8",
                color=RED if chosen else INK,
                bold=chosen,
                size=12,
            )
        self.spot("voiceauto", 328, 620, 123, 39, voice.toggle_auto, PAPER, "#f1ebe6")
        self.text(335, 639, "自动保存", 12, INK, False, "w")
        self.switch(409, 629, voice.auto)
        self.spot("weather", 17, 570, 213, 39, ui.tools.open_weather, "#e3efef", "#cee7e7", 9, True)
        self.spot("notes", 238, 570, 213, 39, ui.tools.open_notes, "#fae9df", "#f6dacf", 9, True)
        # Two understated shortcuts, usable by keyboard as well as the mouse.
        self.text(63, 589, "查天气", 14, "#205862", True, "w")
        self.text(209, 588, "›", 21, "#387077")
        self.text(283, 589, "备忘提醒", 14, RED, True, "w")
        count = len(ui.tools.book.timed)
        if count:
            self.text(403, 589, str(count) + " 条", 11, RED, False, "e")
        self.text(431, 588, "›", 21, RED)
        p = self.n
        cv.create_oval(p(33), p(578), p(47), p(592), fill="#f4b651", outline="")
        for a, b, r in ((36, 593, 5), (43, 590, 8), (51, 593, 5)):
            cv.create_oval(p(a - r), p(b - r), p(a + r), p(b + r), fill="#629da9", outline="")
        cv.create_rectangle(p(36), p(591), p(51), p(598), fill="#629da9", outline="")
        cv.create_oval(p(253), p(579), p(273), p(599), fill="#fff9ef", outline=RED, width=p(2))
        cv.create_line(
            p(263), p(582), p(263), p(589), p(268), p(592), fill=RED, width=p(2), capstyle="round"
        )
        hint = (
            "单击唤醒　·　拖动可连枕头一起移动"
            if ui.player.in_bed
            else (
                "快速甩出可连续回弹　·　滚轮缩放　·　单击互动"
                if ui.cfg.options["bounce"]
                else "已关闭碰撞回弹　·　开启后使用所选力度"
            )
        )
        self.motion_hint = hint
        self.voice_hint = (
            voice.failure
            or (("侧键 " + str(voice.key) + " 唤醒") if voice.key else "侧键已关，点语音提醒录入")
            + "　·　说完自动停止　·　时间不清会先确认"
        )
        self.hint_text = self.text(234, 681, self.voice_hint, 12, RED if voice.failure else SOFT)

    def next_page(self):
        self.page = (self.page + 1) % ((len(self.ui.lib.pool) + 14) // 15)

    def hit(self, e):
        for k, item in self.targets.items():
            l, t, r, b = item[:4]
            if l <= e.x / self.s <= r and t <= e.y / self.s <= b:
                return k
        return None

    def hover(self, k):
        if self.hot == k:
            return
        if self.hot in self.targets:
            hit = self.targets[self.hot]
            self.cv.itemconfigure(hit[4], fill=hit[5])
        self.hot = k
        if k == "voiceauto":
            hint = "开启后，时间与事件明确就保存，可在提示卡里撤销"
        elif isinstance(k, tuple) and k[0] == "voicekey":
            hint = "侧键 4 通常是后退键，侧键 5 是前进键。选中后专用于语音"
        elif k in ("voice", None):
            hint = self.voice_hint
        else:
            hint = self.motion_hint
        self.cv.itemconfigure(self.hint_text, text=hint)
        self.cv.config(cursor="hand2" if k else "")
        if k in self.targets:
            hit = self.targets[k]
            self.cv.itemconfigure(hit[4], fill=hit[6])
            self.idx = self.keys.index(k)

    def choose(self, k):
        if not self.win or k not in self.targets:
            return
        *_, cb, closing = self.targets[k]
        if closing:
            self.close()
        cb()
        if self.win:
            self.redraw()

    def keyboard(self, e):
        k = e.keysym
        if k == "Escape":
            self.close()
        elif k in ("Return", "space"):
            self.choose(self.hot)
        elif k in ("Tab", "Left", "Right", "Up", "Down"):
            inc = {"Left": -1, "Right": 1, "Up": -5, "Down": 5}.get(k, -1 if e.state & 1 else 1)
            self.hover(self.keys[(self.idx + inc) % len(self.keys)])
        return "break"

    def open(self, px, py, area, dpi):
        if self.win:
            self.close()
            return
        self.opened = clock()
        l, t, r, b = area
        self.s = min(dpi, (r - l - 10) / self.W, (b - t - 10) / self.H)
        if self.photo_size != self.s:
            self.photos.clear()
            self.photo_size = self.s
        w, h = self.n(self.W), self.n(self.H)
        x = int(clamp(l + 4, r - w - 4, px + 8 if px + w + 10 <= r else px - w - 8))
        y = int(clamp(t + 4, b - h - 4, py - self.n(65)))
        win = tk.Toplevel(self.ui.root)
        self.win = win
        win.withdraw()
        win.title("鹤玉 · 控制面板")
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=PAPER)
        win.geometry(f"{w}x{h}+{x}+{y}")
        self.cv = tk.Canvas(win, bg=PAPER, width=w, height=h, highlightthickness=0, borderwidth=0)
        self.cv.pack()
        self.page = 0
        self.redraw()
        self.cv.bind("<Motion>", lambda e: self.hover(self.hit(e)))
        self.cv.bind("<Leave>", lambda _: self.hover(None))
        self.cv.bind("<ButtonRelease-1>", lambda e: self.choose(self.hit(e)))
        self.cv.bind("<Button-3>", lambda _: self.close())
        self.cv.bind("<MouseWheel>", self.wheel)
        win.bind("<KeyPress>", self.keyboard)
        win.update_idletasks()
        win.deiconify()
        win.lift()
        win.update_idletasks()
        handle = W.HWND(int(win.frame(), 0))
        if not self.ui.test:
            C.windll.user32.SetForegroundWindow(handle)
            win.focus_force()
        win.bind("<FocusOut>", self.focus_out)

    def wheel(self, e):
        if e.delta:
            self.ui.zoom(1 if e.delta > 0 else -1)
            self.redraw()

    def focus_out(self, e):
        if self.win and not self.focus_timer:
            self.focus_timer = self.ui.root.after(80, self.check_focus)

    def check_focus(self):
        self.focus_timer = None
        if self.win and not self.win.focus_displayof():
            self.close()

    def close(self):
        if self.focus_timer:
            self.ui.root.after_cancel(self.focus_timer)
            self.focus_timer = None
        if self.win:
            win, self.win = self.win, None
            win.withdraw()
            win.destroy()
            if not self.ui.hidden:
                self.ui.player.pause_for(clock() - max(self.ui.player.start, self.opened))
            self.ui.last_panel_close = clock()
