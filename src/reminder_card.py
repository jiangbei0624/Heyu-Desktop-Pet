"""Non-activating reminder card shared by alarms and speech feedback."""

import tkinter as tk
from datetime import datetime
from tkinter import font as tkfont

from memos import MemoError
from sheets import Sheet
from valley import Valley, silhouette
from valley_art import BRICK, BROWN, COCOA, LEAF, TAUPE, card, tag_image

WIDTH, HEIGHT = 438, 214
LEFT = 158
COL = WIDTH - LEFT - 23


def date_label(stamp, now):
    dt = datetime.fromtimestamp(stamp)
    today = datetime.fromtimestamp(now).date()
    delta = (dt.date() - today).days
    name = {-1: "昨天", 0: "今天", 1: "明天", 2: "后天"}.get(delta)
    day = f"{dt.month}月{dt.day}日"
    if dt.year != today.year:
        day = f"{dt.year}年" + day
    clock = dt.strftime("%H:%M:%S" if dt.second else "%H:%M")
    return (name or "周" + "一二三四五六日"[dt.weekday()]) + "  " + clock + "   ·   " + day


def wrap(text, font, width):
    """Break only between characters, keeping explicit newlines and punctuation."""
    rows = []
    for para in text.split("\n"):
        line = ""
        n = 0
        for ch in para.expandtabs(4):
            size = font.measure(ch)
            if n + size > width and line:
                if ch in "、；，。？！：）》」”…" and len(line) > 1:
                    rows.append(line[:-1])
                    line = line[-1]
                    n = font.measure(line)
                else:
                    rows.append(line)
                    line = ""
                    n = 0
            line += ch
            n += size
        rows.append(line)
    if len(rows) == 2 and "\n" not in text:
        # Prefer a pause between two clauses over an orphan word on the second row.
        # Otherwise use a balanced wrap without changing the text.
        phrase = "".join(rows)
        candidates = []
        for i in range(1, len(phrase)):
            if phrase[i] in "、；，。？！：）》」”…,.;?!:" or phrase[i - 1] in "（《「“(":
                continue
            if (
                phrase[i - 1].isascii()
                and phrase[i - 1].isalnum()
                and phrase[i].isascii()
                and phrase[i].isalnum()
            ):
                continue
            left, right = phrase[:i], phrase[i:]
            a, b = font.measure(left), font.measure(right)
            if max(a, b) > width:
                continue
            pause = bool(
                left[-1] in "、；，。？！：,;!? "
                or right.startswith(
                    ("然后", "记得", "还有", "顺便", "以及", "一起", "同时", "再去", "和我", "帮我")
                )
            )
            penalty = abs(a - b) + max(0, b - a) * 0.18 - (width * 0.78 if pause else 0)
            candidates.append((penalty, i))
        if candidates:
            i = min(candidates)[1]
            rows = [phrase[:i], phrase[i:]]
    return rows


class Popup(Sheet):
    def __init__(self, host, key, title):
        super().__init__(host, key, title, WIDTH, HEIGHT, alert=True)
        self.surface = self.v = Valley(self, 0, 0, WIDTH, HEIGHT)
        self.shape = None

    def scene(self, pose, greeting, mark="bell", height=HEIGHT):
        v = self.v
        v.clear()
        if self.h != height:
            self.h = height
            v.cv.place_configure(height=self.n(height))
            self.position()
        pic = card(self.host.ui.lib[pose], pose, WIDTH, height, self.n(WIDTH), self.n(height))
        v.background(pic)
        self.shape = silhouette(self.win, pic)
        v.picture(tag_image(self.n(70), self.n(28)), LEFT + 35, 48)
        v.mark(mark, LEFT + 16, 48, 19, "#774c26")
        v.display(LEFT + 29, 47, "鹤玉", 15, "#5d4024", 34)
        self.title = None
        self.greeting(greeting)
        return v

    def greeting(self, value):
        if self.title is not None:
            self.v.cv.delete(self.title)
        self.title = self.v.display(LEFT + 79, 47, value, 16, COCOA, 155)

    def timestamp(self, due, y=124):
        v = self.v
        v.mark("clock", LEFT + 10, y, 19, LEAF)
        stamp = date_label(due, self.host.book.now())
        size = 15
        if v.fit(stamp, COL - 19, size, True) != stamp:
            size = 13
        v.display(LEFT + 24, y, stamp, size, LEAF, COL - 24)

    def brief(self, message, *, clip=False):
        # Short commands get the largest type, longer ones use two balanced lines.
        for size in (22, 20, 18, 16):
            font = tkfont.Font(root=self.win, font=self.v.font(size, True, message))
            rows = wrap(message, font, self.n(COL - 2))
            if len(rows) == 1 or (size <= 18 and len(rows) == 2):
                break
        if len(rows) > 2:
            if not clip:
                return False
            rows = [rows[0], self.v.fit(" ".join(rows[1:]), COL - 2, size, True)]
        for i, s in enumerate(rows):
            y = 86 if len(rows) == 1 else 76 + 22 * i
            self.v.display(LEFT, y, s, size, BROWN, COL)
        return True

    def body(self, message, size=15, color=TAUPE):
        v = self.v
        label = v.text(LEFT, 99, message, size, color, False, "w")
        v.cv.itemconfigure(label, width=self.n(COL), justify="left")
        return label

    @property
    def action_y(self):
        return self.h - 65


class Alarm(Popup):
    """One click per acknowledgement. Only the selected memo is changed."""

    def __init__(self, host, ready):
        super().__init__(host, "alert", "到点提醒")
        self.current = None
        self.win.protocol("WM_DELETE_WINDOW", lambda: self.ack(True))
        self.configure(ready)
        self.show()

    def configure(self, ready):
        self.ready = ready
        if self.current not in ready:
            self.current = ready[0]
        item = self.current
        v = self.v
        measure = tkfont.Font(root=self.win, font=v.font(16, True, item.text))
        rows = wrap(item.text, measure, self.n(COL - 2))
        long = len(rows) > 2
        height = HEIGHT
        if long:
            rows = wrap(item.text, measure, self.n(354))
            l, t, r, b = self.host.ui.player.layout.area
            line = measure.metrics("linespace") + self.n(3)
            max_lines = max(2, min(6, (b - t - self.n(HEIGHT) - 30) // line))
            body_px = min(len(rows), max_lines) * line
            height += round(body_px / self.s) + 16
        show_more = len(ready) > 1
        self.scene("wave", "到点啦" if show_more else "到时间啦！", "bell", height)
        if show_more:
            label = f"共 {len(ready)} 条"
            v.button(
                "more", 304, 29, 106, 37, label, self.next_item, style="oat", mark="next", size=13
            )
        if long:
            v.display(LEFT, 86, "有件事要提醒你", 20, BROWN, COL)
            self.timestamp(item.due, 120)
            self.long_message(rows, body_px)
        else:
            self.message = None
            self.brief(item.text, clip=True)
            self.timestamp(item.due)
        self.error = v.text(LEFT, 143, "", 12, BRICK, True, "w")
        y = self.action_y
        v.button(
            "later",
            16,
            y,
            202,
            48,
            "5 分钟后再提醒",
            lambda: self.ack(True),
            style="oat",
            mark="snooze",
            size=15,
        )
        v.button(
            "done",
            222,
            y,
            200,
            48,
            "标记完成",
            lambda: self.ack(False),
            primary=True,
            mark="tick",
            size=16,
        )

    def long_message(self, rows, body_px):
        v = self.v
        color = "#fbf0d6"
        y = 145
        h = round(body_px / self.s)
        v.rect(19, y, 400, h + 15, color, 16)
        self.message = txt = tk.Text(
            v.cv,
            wrap="char",
            bg=color,
            fg=BROWN,
            bd=0,
            highlightthickness=0,
            font=v.font(16, True, "".join(rows)),
            padx=0,
            pady=0,
            spacing3=self.n(3),
            insertwidth=0,
            takefocus=False,
            relief="flat",
            cursor="arrow",
        )
        v.widget(txt, 33, y + 7, 358, h)
        # Pre-wrap the read-only view so punctuation stays with its preceding word.
        # Native wrapping remains a fallback for glyphs from another font.
        txt.insert("1.0", "\n".join(rows))
        txt.configure(state="disabled")
        # A narrow custom scrollbar. Mouse wheel and thumb drag both work.
        bar = tk.Canvas(v.cv, bg=color, bd=0, highlightthickness=0, cursor="hand2")
        length = self.n(h - 2)
        center = self.n(7)
        bar.create_line(
            center, 3, center, length - 3, fill="#ebdebd", width=max(3, self.n(5)), capstyle="round"
        )
        knob = bar.create_line(
            center, 3, center, length - 3, fill="#967640", width=max(3, self.n(5)), capstyle="round"
        )
        delta = 0.0

        def sync(a, b):
            a, b = float(a), float(b)
            if a <= 0 and b >= 1:
                bar.place_forget()
            else:
                v.widget(bar, 395, y + 8, 14, h - 2)
                bar.coords(knob, center, 3 + (length - 6) * a, center, 3 + (length - 6) * b)

        def drag(e):
            nonlocal delta
            a, b = txt.yview()
            f = (e.y - 3) / max(1, length - 6)
            if e.type == tk.EventType.ButtonPress:
                delta = f - a if a <= f <= b else (b - a) / 2
            txt.yview_moveto(max(0, min(1, f - delta)))

        # Tk estimates wrapped line lengths lazily. The initial thumb should
        # be visible while it lays out any fallback glyphs.
        line_count = max(1, len(rows))
        sync(
            0,
            min(
                1,
                body_px
                / (
                    line_count
                    * (tkfont.Font(root=txt, font=txt["font"]).metrics("linespace") + self.n(3))
                ),
            ),
        )
        txt.configure(yscrollcommand=sync)
        bar.bind("<Button-1>", drag)
        bar.bind("<B1-Motion>", drag)

        def scroll(e):
            txt.yview_scroll(-1 if e.delta > 0 else 1, "units")
            return "break"

        for obj in (bar, txt):
            obj.bind("<MouseWheel>", scroll)

    def next_item(self):
        self.current = self.ready[(self.ready.index(self.current) + 1) % len(self.ready)]
        self.configure(self.ready)

    def ack(self, later):
        key = self.current.id
        try:
            if later:
                self.host.book.snooze(key)
            else:
                self.host.book.complete(key)
        except MemoError:
            self.v.cv.itemconfigure(self.error, text="保存失败，请重试")
            return
        notes = self.host.notes
        if notes and notes.edit_id == key:
            if notes.initial == notes.draft():
                notes.reset()
            else:
                # Retain an unsaved draft, but don't silently reopen a completed item.
                notes.edit_id = None
                notes.form.cv.itemconfigure(notes.heading, text="另存为新备忘")
                notes.status("原提醒已处理，保存将另建备忘。", BRICK)
        self.host.changed()
