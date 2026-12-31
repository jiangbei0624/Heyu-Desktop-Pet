"""One voice session, shown in a non-activating card or editable confirmation."""

import math
from datetime import datetime

from memos import MAX_TEXT, MemoError, note_text, parse_local
from reminder_card import LEFT, Popup
from sheets import Sheet
from valley import Valley, caption
from valley_art import BRICK, BROWN, COCOA, LEAF, TAUPE, banner, mix
from voice_session import MAX_CAPTURE


class VoiceCard(Popup):
    def __init__(self, flow, *, listening=True):
        super().__init__(flow.host, "voice_card", "语音提醒")
        self.flow = flow
        self.win.protocol("WM_DELETE_WINDOW", flow.cancel)
        self.stage = ""
        self.history = [0.0] * 23
        if listening:
            self.draw_listening()
            self.show()

    def draw_listening(self):
        v = self.scene("curious", "正在打开麦克风…", "mic")
        self.stage = "start"
        self.bar = []
        self.last_seconds = -1
        self.changed = False
        self.timer = v.text(414, 87, "本地识别", 13, TAUPE, True, "e")
        for i in range(len(self.history)):
            x = LEFT + 6 + 8 * i
            color = "#%02x%02x%02x" % mix("#5c9b74", "#e59925", i / 22)
            self.bar.append(
                v.cv.create_line(
                    self.n(x),
                    self.n(86),
                    self.n(x),
                    self.n(88),
                    fill=color,
                    width=self.n(4.3),
                    capstyle="round",
                )
            )
        self.help = v.text(LEFT, 123, "试试说「十分钟后提醒我喝水」", 14, COCOA, True, "w")
        y = self.action_y
        v.button("cancel", 16, y, 145, 48, "取消", self.flow.cancel, mark="cancel")
        v.button(
            "stop", 165, y, 257, 48, "说好了", self.flow.finish, primary=True, mark="check", size=16
        )

    def level(self, session):
        if self.stage != "listening":
            return
        v = self.v
        self.history.pop(0)
        self.history.append(min(1, math.sqrt(session.level)))
        for i, (bar, level) in enumerate(zip(self.bar, self.history)):
            h = 0.7 + 14 * level
            x = LEFT + 6 + 8 * i
            v.cv.coords(bar, self.n(x), self.n(87 - h), self.n(x), self.n(87 + h))
        stamp = int(session.seconds)
        if stamp != self.last_seconds:
            self.last_seconds = stamp
            v.cv.itemconfigure(self.timer, text=f"{stamp:02d} / {MAX_CAPTURE} 秒")
        if session.heard and not self.changed:
            self.changed = True
            self.greeting("我在听呢…")
            hint = "说完停一停，或再按一次侧键" if self.flow.key else "说完停一停，我就记下来"
            v.cv.itemconfigure(self.help, text=hint)

    def listening(self):
        self.stage = "listening"
        self.greeting("请说时间和事情")

    def decoding(self):
        self.stage = "decoding"
        v = self.scene("bow", "正在整理提醒…", "note")
        v.display(LEFT, 87, "麦克风已关闭", 20, BROWN, 253)
        v.text(LEFT, 124, "正在本机识别，录音不会保存。", 14, TAUPE, False, "w")
        v.button("cancel", 16, self.action_y, 406, 48, "取消", self.flow.cancel, mark="cancel")

    def saved(self, item):
        self.stage = "saved"
        v = self.scene("heart", "记好啦，到时叫你！", "tick")
        self.brief(item.text, clip=True)
        self.timestamp(item.due)
        y = self.action_y
        v.button("undo", 16, y, 105, 48, "撤销", lambda: self.flow.undo(item), mark="undo")
        v.button("edit", 124, y, 108, 48, "修改", lambda: self.flow.edit(item), mark="pencil")
        v.button(
            "ok", 235, y, 187, 48, "知道了", self.flow.cancel, mark="check", primary=True, size=16
        )

    def message(self, message, retry=True):
        self.stage = "message"
        v = self.scene(
            "curious" if retry else "fan",
            "再说一次吧" if retry else "语音提醒",
            "mic" if retry else "note",
        )
        self.body(message, 15, BRICK if retry else BROWN)
        y = self.action_y
        if retry:
            v.button("cancel", 16, y, 148, 48, "关闭", self.flow.cancel, mark="cancel")
            v.button("retry", 168, y, 254, 48, "重新说", self.flow.start, primary=True, mark="mic")
        else:
            v.button("ok", 16, y, 406, 48, "知道了", self.flow.cancel, primary=True, mark="check")


class VoiceReview(Sheet):
    """The microphone is closed here. The manual draft is independent."""

    def __init__(self, flow, intent, original=None):
        self.has_raw = bool(intent.raw and not original and intent.raw != intent.text)
        height = 377 if self.has_raw else 347
        w = 468
        super().__init__(flow.host, "voice_review", "确认语音提醒", w, height)
        self.flow = flow
        self.original = original
        self.view = v = Valley(self, 0, 0, w, height)
        v.background(banner(self.host.ui.lib["curious"], "curious", w, 89, self.n(w), self.n(89)))
        v.mark("pencil" if original else "mic", 32, 31, 24, LEAF)
        v.display(51, 31, "修改提醒" if original else "确认语音提醒", 21, BROWN, 150)
        v.text(211, 33, "麦克风已关闭", 12, LEAF, True, "w")
        self.hint = v.text(21, 63, "", 13, BRICK, False, "w")
        self.status(intent.reason or "确认一下时间和事项吧。", BRICK if intent.reason else TAUPE)
        v.text(22, 104, "提醒内容", 15, COCOA, True, "w")
        self.event = v.field(22, 121, 424, 44, value=intent.text, size=16)
        v.mark("date", 32, 190, 18, LEAF)
        v.text(46, 190, "日期", 15, COCOA, True, "w")
        v.mark("clock", 254, 190, 19, LEAF)
        v.text(269, 190, "时间", 15, COCOA, True, "w")
        v.text(441, 191, "24 小时制", 12, TAUPE, False, "e")
        local = datetime.fromtimestamp(intent.due or self.host.book.now())
        self.day = v.field(
            22, 207, 204, 44, value=(intent.day or local).strftime("%Y-%m-%d"), size=16
        )
        at = local.strftime("%H:%M:%S" if local.second else "%H:%M") if intent.due else ""
        self.at = v.field(244, 207, 202, 44, value=at, size=16)
        for widget in (self.event, self.day, self.at):
            widget.bind("<Return>", lambda e: self.save())
        if self.has_raw:
            v.text(23, 275, v.fit("听到的是「" + intent.raw + "」", 422, 13), 13, TAUPE, False, "w")
        if not original:
            v.button(
                "again", 19, height - 72, 129, 49, "重新说", self.again, mark="mic", style="leaf"
            )
        v.button(
            "cancel",
            162 if not original else 19,
            height - 72,
            104 if not original else 174,
            49,
            "取消",
            self.close,
        )
        v.button(
            "save",
            270 if not original else 198,
            height - 72,
            179 if not original else 251,
            49,
            "保存提醒",
            self.save,
            primary=True,
            size=16,
            mark="tick",
        )
        self.show(self.at if intent.text and not intent.due else self.event)
        caption(self.win)

    def status(self, message, color=BRICK):
        self.view.cv.itemconfigure(self.hint, text=self.view.fit(message, 303, 13), fill=color)

    def again(self):
        self.close()
        self.flow.start()

    def save(self):
        if not self.win:
            return "break"
        try:
            event = note_text(self.event.get())
            if len(event) > MAX_TEXT:
                raise MemoError("这条提醒太长，请精简后再试。")
            stamp = parse_local(self.day.get(), self.at.get(), self.host.book.now())
            if self.original and self.host.book.find(self.original.id) != self.original:
                raise MemoError("这条备忘已被修改或处理，请从备忘录查看。")
            item = self.host.book.save(event, stamp, self.original.id if self.original else None)
        except MemoError as e:
            self.status(str(e))
            return "break"
        original = self.original
        self.close()
        self.flow.success(item, original)
        return "break"
