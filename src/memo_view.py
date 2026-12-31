"""Self-contained local memo editor, paged list and voice entry."""

import math
from datetime import datetime, timedelta

from memos import MAX_TEXT, MemoError, format_time, note_text, parse_local
from sheets import Sheet
from valley import Valley, caption
from valley_art import BRICK, BROWN, COCOA, LEAF, TAUPE, WHITE, banner


class MemoSheet(Sheet):
    PAGE = 3

    def __init__(self, host):
        super().__init__(host, "notes", "备忘提醒", 492, 650)
        self.book = host.book
        self.done = False
        self.page = 0
        self.edit_id = None
        self.confirm = None
        self.timed = True
        self.form = v = Valley(self, 0, 0, 492, 336)
        self.list = Valley(self, 0, 336, 492, 272)
        foot = Valley(self, 0, 608, 492, 42)
        v.background(banner(host.ui.lib["fan"], "fan", 492, 89, self.n(492), self.n(89)))
        v.mark("note", 34, 31, 25, LEAF)
        self.heading = v.text(54, 31, "新建备忘", 22, BROWN, True, "w")
        self.count = v.text(25, 63, "", 13, TAUPE, False, "w")
        self.body = v.field(23, 93, 446, 75, multiline=True, size=16)
        self.body.bind("<<Modified>>", self.count_chars)
        self.body.bind("<Control-Return>", lambda e: self.save())
        self.body.bind("<Control-KP_Enter>", lambda e: self.save())
        self.mode = Valley(self, 20, 178, 126, 44)
        self.date = v.field(152, 180, 169, 40, size=15)
        self.at = v.field(330, 180, 139, 40, size=15)
        for entry in (self.date, self.at):
            entry.bind("<Return>", lambda e: self.save())
        for i, (label, delay) in enumerate(
            (("1 分钟后", 1), ("10 分钟后", 10), ("1 小时后", 60), ("明早 9 点", None))
        ):
            v.button(
                ("quick", i),
                20 + i * 114,
                228,
                110,
                41,
                label,
                lambda d=delay: self.quick(d),
                size=14,
            )
        self.message = v.text(24, 296, "", 13, TAUPE, False, "w")
        self.actions = Valley(self, 268, 272, 204, 48)
        self.speech = Valley(self, 205, 17, 130, 45)
        self.speech.button(
            "voice",
            0,
            0,
            130,
            45,
            "语音新建",
            host.voice.trigger,
            style="leaf",
            mark="mic",
            size=14,
        )
        v.line(24, 327, 468, "#e8daba")
        foot.text(246, 19, "按本机时间提醒。退出后错过的提醒，下次启动时会补发。", 12, TAUPE)
        self.reset()
        self.redraw()
        if self.book.error:
            self.status(self.book.error, BRICK)
        self.show(self.body)
        caption(self.win)

    def count_chars(self, event=None):
        if self.body.edit_modified():
            self.body.edit_modified(False)
        n = len(self.body.get("1.0", "end-1c"))
        self.form.cv.itemconfigure(
            self.count, text=f"{n} / {MAX_TEXT}", fill=BRICK if n > MAX_TEXT else TAUPE
        )

    def set_time(self, stamp, seconds=False):
        dt = datetime.fromtimestamp(stamp)
        for entry, text in [
            (self.date, dt.strftime("%Y-%m-%d")),
            (self.at, dt.strftime("%H:%M:%S" if seconds or dt.second else "%H:%M")),
        ]:
            entry.configure(state="normal")
            entry.delete(0, "end")
            entry.insert(0, text)

    def set_mode(self, timed):
        self.timed = timed
        for entry in (self.date, self.at):
            entry.configure(
                state="normal" if timed else "disabled",
                disabledforeground="#a3a1a2",
                disabledbackground=WHITE,
            )
        v = self.mode
        v.clear()
        v.button(
            "mode",
            0,
            0,
            126,
            44,
            "到点提醒" if timed else "只记事",
            self.toggle,
            style="leaf" if timed else "oat",
            mark="alarm" if timed else "note",
            size=14,
        )

    def toggle(self):
        self.set_mode(not self.timed)
        self.status("按设定的日期和时间提醒。" if self.timed else "只保存文字，不会弹窗提醒。")

    def quick(self, minutes):
        now = self.book.now()
        if minutes is None:
            tomorrow = datetime.fromtimestamp(now) + timedelta(days=1)
            stamp = tomorrow.replace(hour=9, minute=0, second=0, microsecond=0).timestamp()
        else:
            stamp = math.ceil(now) + minutes * 60
        self.set_mode(True)
        self.set_time(stamp)
        self.status("时间已选好，记得点保存。")

    def status(self, value, color=TAUPE):
        # Long validation messages use the entire second line to stay readable.
        self.form.cv.itemconfigure(
            self.message, text=value, fill=color, width=self.n(244), justify="left"
        )

    def reset(self, memo=None):
        self.edit_id = memo.id if memo else None
        self.confirm = None
        self.body.delete("1.0", "end")
        if memo:
            self.body.insert("1.0", memo.text)
        self.body.edit_reset()
        self.count_chars()
        now = self.book.now()
        stamp = (
            memo.due if memo and memo.due and memo.due > now else math.ceil((now + 600) / 60) * 60
        )
        self.set_time(stamp)
        self.set_mode(not memo or memo.due is not None or memo.done)
        self.form.cv.itemconfigure(
            self.heading,
            text="重新提醒" if memo and memo.done else ("编辑备忘" if memo else "新建备忘"),
        )
        v = self.actions
        v.clear()
        if memo:
            v.button("cancel", 0, 0, 74, 48, "取消", self.cancel_edit, style="soft", size=14)
        v.button(
            "save",
            76 if memo else 42,
            0,
            128 if memo else 162,
            48,
            "保存修改" if memo else "保存备忘",
            self.save,
            primary=True,
            mark="tick",
            size=15,
        )
        self.status("选个新的提醒时间。" if memo and memo.done else "按 Ctrl + Enter 快速保存")
        self.initial = self.draft()

    def draft(self):
        return self.body.get("1.0", "end-1c"), self.timed, self.date.get(), self.at.get()

    def cancel_edit(self):
        self.reset()
        self.redraw()

    def save(self):

        text, timed, day, at = self.draft()
        try:
            text = note_text(text)
            stamp = parse_local(day, at, self.book.now()) if timed else None
            item = self.book.save(text, stamp, self.edit_id)
        except MemoError as exc:
            self.status(str(exc), BRICK)
            return "break"
        self.done = False
        self.page = tuple(m for m in self.book.items if not m.done).index(item) // self.PAGE
        self.reset()
        self.status("已保存  ·  " + format_time(item.due, True), LEAF)
        self.host.changed()
        self.body.focus_set()
        return "break"

    def edit(self, item):
        if self.draft() != self.initial and self.body.get("1.0", "end-1c").strip():
            self.status("先保存正在输入的备忘吧。", BRICK)
            return
        self.reset(item)
        self.redraw()
        self.body.focus_set()

    def modify(self, key, delete=False):
        if delete and self.confirm != key:
            self.confirm = key
            self.redraw()
            return
        try:
            if delete:
                self.book.delete(key)
            else:
                self.book.complete(key)
        except MemoError as exc:
            self.status(str(exc), BRICK)
            return
        if self.edit_id == key:
            self.reset()
        self.confirm = None
        self.status("已删除这条备忘。" if delete else "已移到「已完成」。", LEAF)
        self.host.changed()

    def cancel_delete(self):
        self.confirm = None
        self.redraw()

    def goto(self, done, page):
        self.done = done
        self.page = page
        self.confirm = None
        self.redraw()

    def redraw(self):
        view = self.list
        view.clear()
        rows = tuple(m for m in self.book.items if m.done == self.done)
        total = max(1, math.ceil(len(rows) / self.PAGE))
        self.page = max(0, min(self.page, total - 1))
        for i, tab in enumerate(("待办", "已完成")):
            active = self.done == bool(i)
            count = sum(m.done == bool(i) for m in self.book.items)
            view.button(
                ("tab", i),
                20 + i * 108,
                0,
                106,
                40,
                tab + "  " + str(count),
                lambda n=i: self.goto(bool(n), 0),
                style="leaf" if active else "soft",
                color=LEAF if active else TAUPE,
                size=14,
            )
        if self.page:
            view.button(
                "prev", 322, 0, 43, 40, "‹", lambda: self.goto(self.done, self.page - 1), size=20
            )
        if total > 1:
            view.text(396, 20, f"{self.page + 1} / {total}", 13, TAUPE, True)
        if self.page + 1 < total:
            view.button(
                "next", 430, 0, 43, 40, "›", lambda: self.goto(self.done, self.page + 1), size=20
            )
        if not rows:
            view.pet("tea" if not self.done else "bow", 246, 127, 119, 132)
            view.text(
                246,
                220,
                "还没有完成的备忘。" if self.done else "写下来吧，到了时间我叫你。",
                16,
                COCOA,
                True,
            )
            return
        now = self.book.now()
        for i, m in enumerate(rows[self.page * self.PAGE : (self.page + 1) * self.PAGE]):
            y = 48 + i * 74
            current = m.id == self.edit_id
            overdue = not m.done and m.due and m.due <= now
            fill = "#fff0c8" if current else ("#ffeedb" if overdue else WHITE)
            border = "#ebc873" if current else "#eee0bc"
            view.rect(22, y, 448, 67, border, 18)
            view.rect(23, y + 1, 446, 65, fill, 17)
            view.text(37, y + 21, view.fit(m.text, 238, 16, True), 16, BROWN, True, "w")
            date_text = format_time(m.due, True)
            if overdue:
                date_text = "已到点  ·  " + date_text
            tone = BRICK if overdue else TAUPE
            view.mark("alarm" if overdue else ("clock" if m.due else "note"), 44, y + 46, 16, tone)
            view.text(57, y + 46, date_text, 12, tone, False, "w")
            if self.confirm == m.id:
                view.button(
                    ("cancel", m.id),
                    285,
                    y + 13,
                    65,
                    41,
                    "取消",
                    self.cancel_delete,
                    style="oat",
                    matte=fill,
                    size=13,
                )
                view.button(
                    ("yes", m.id),
                    352,
                    y + 13,
                    106,
                    41,
                    "确认删除",
                    lambda k=m.id: self.modify(k, True),
                    style="rose",
                    matte=fill,
                    size=14,
                )
                continue
            view.button(
                ("edit", m.id),
                284,
                y + 13,
                111 if m.done else 56,
                41,
                "再提醒" if m.done else "编辑",
                lambda item=m: self.edit(item),
                style="oat",
                matte=fill,
                size=13,
            )
            if not m.done:
                view.button(
                    ("finish", m.id),
                    341,
                    y + 13,
                    57,
                    41,
                    "完成",
                    lambda k=m.id: self.modify(k),
                    style="leaf",
                    matte=fill,
                    size=13,
                )
            view.button(
                ("delete", m.id),
                399,
                y + 13,
                58,
                41,
                "删除",
                lambda k=m.id: self.modify(k, True),
                style="rose",
                matte=fill,
                size=13,
            )
