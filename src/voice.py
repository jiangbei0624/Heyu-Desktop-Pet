"""Bridge between a deliberate user gesture, local ASR and the existing memo book."""

import json
import queue
from dataclasses import replace
from time import perf_counter

from memos import MemoError
from sidekey import SideKey
from voice_parse import Intent, parse
from voice_session import VoiceWorker
from voice_view import VoiceCard, VoiceReview

DEFAULT_KEY = 5
DEFAULT_AUTO = True


class Options:
    def __init__(self, path):
        self.path = path
        self.key = DEFAULT_KEY
        self.auto = DEFAULT_AUTO
        if path is None:
            return
        try:
            data = json.loads(path.read_text("utf8"))
            if type(data.get("button")) is int and data["button"] in (0, 4, 5):
                self.key = data["button"]
            if type(data.get("auto")) is bool:
                self.auto = data["auto"]
        except (ValueError, OSError, AttributeError, RecursionError):
            pass

    def save(self):
        if not self.path:
            return True
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps({"button": self.key, "auto": self.auto}), "utf8")
            temp.replace(self.path)
            return True
        except OSError:
            return False


class Voice:
    def __init__(self, host, folder):
        self.host = host
        self.ui = host.ui
        self.root = self.ui.root
        self.options = Options(folder / "voice_v1.json" if folder is not None else None)
        self.worker = VoiceWorker()
        self.hook = self.session = self.timer = self.dismiss = None
        self.original = None
        self.failure = ""
        self.closed = False
        self.host.voice_card = self.host.voice_review = None
        self.set_key(self.options.key, persist=False)

    @property
    def key(self):
        return self.options.key

    @property
    def auto(self):
        return self.options.auto

    @property
    def card(self):
        return self.host.voice_card

    def set_key(self, key, persist=True):
        if key not in (0, 4, 5):
            return
        if self.hook:
            self.hook.close()
            self.hook = None
        self.failure = ""
        self.options.key = key
        if key and not self.ui.test:
            try:
                self.hook = SideKey(key)
            except (RuntimeError, OSError):
                self.failure = "侧键没有启用，仍可点「语音提醒」"
        if persist and not self.options.save():
            self.failure = "本次设置已生效，但无法保存在电脑上"
        if not key and self.session:
            self.cancel()
        self.schedule()

    def toggle_auto(self):
        self.options.auto = not self.auto
        if not self.options.save():
            self.failure = "本次设置已生效，但无法保存在电脑上"

    def schedule(self):
        if self.timer is None and not self.closed and (self.hook or self.session):
            self.timer = self.root.after(36, self.pump)

    def pump(self):
        self.timer = None
        if self.closed or self.ui.closing:
            return
        if self.hook and self.hook.take():
            self.trigger()
        s = self.session
        if s:
            while self.session is s:
                try:
                    kind, text = s.events.get_nowait()
                except queue.Empty:
                    break
                if s.cancelled.is_set():
                    break
                if kind == "listening":
                    self.card.listening()
                elif kind == "decoding":
                    self.card.decoding()
                elif kind == "result":
                    self.session = None
                    self.recognized(text, s.ended, s.cut)
                elif kind == "error":
                    self.session = None
                    self.message(text)
            if self.session and self.card:
                self.card.level(self.session)
        self.schedule()

    def trigger(self):
        if self.session:
            self.finish()
        elif self.host.voice_review:
            self.host.voice_review.show(self.host.voice_review.event)
        else:
            self.start()

    def start(self):
        if self.closed or self.ui.closing or self.session:
            return
        self.ui.panel.close()
        if self.host.voice_review:
            self.host.voice_review.show(self.host.voice_review.event)
            return
        self.cancel()
        p = self.ui.player
        if not self.ui.hidden and not p.dragging:
            now = perf_counter()
            if p.in_bed:
                p.request_wake(now)
            else:
                p.routine.touch(now)
            self.ui.refresh()
        self.host.voice_card = VoiceCard(self)
        try:
            self.session = self.worker.start()
        except RuntimeError:
            self.message("语音暂时无法启动，仍可以在备忘录里输入。")
        self.schedule()

    def finish(self):
        if self.session and self.card and self.card.stage in ("start", "listening"):
            self.session.finished.set()

    def recognized(self, text, reference, cut=False):
        intent = parse(text, reference)
        if intent.cancel:
            self.message("已取消，没有保存提醒。", False)
            return
        if cut:
            intent = replace(intent, reason="这次说得比较长，请检查内容是否完整。")
        if intent.clear and self.auto:
            try:
                item = self.host.book.save(intent.text, intent.due)
            except MemoError as e:
                intent = Intent(intent.raw, intent.text, intent.due, str(e))
            else:
                self.success(item)
                return
        self.review(intent)

    def review(self, intent, original=None):
        self.cancel()
        self.host.voice_review = VoiceReview(self, intent, original)

    def edit(self, item):
        if self.host.book.find(item.id) != item:
            self.message("这条提醒已有变化，请从备忘录查看。", False)
            return
        self.review(Intent(item.text, item.text, item.due), item)

    def success(self, item, original=None):
        self.original = original
        self.host.changed()
        if not self.card:
            self.host.voice_card = VoiceCard(self, listening=False)
        self.card.saved(item)
        self.card.show()
        if self.ui.cfg.options["sound"]:
            self.ui.sound.play()
        self.close_after(max(0.5, min(12, item.due - self.host.book.now() - 0.25)))

    def undo(self, item):
        # Never undo a different reminder, or a later edit or completion.
        if self.host.book.find(item.id) != item:
            self.message("这条提醒已有变化，请从备忘录查看。", False)
            return
        try:
            if self.original:
                self.host.book.save(self.original.text, self.original.due, self.original.id)
            else:
                self.host.book.delete(item.id)
        except MemoError as e:
            self.message(str(e), False)
            return
        self.host.changed()
        self.message("已撤销这次修改。" if self.original else "已撤销这条提醒。", False)

    def message(self, text, retry=True):
        if not self.card:
            self.host.voice_card = VoiceCard(self, listening=False)
        self.card.message(text, retry)
        self.card.show()
        self.close_after(9 if retry else 3)

    def close_after(self, seconds):
        if self.dismiss:
            self.root.after_cancel(self.dismiss)
        self.dismiss = self.root.after(round(1000 * seconds), self.cancel)

    def cancel(self):
        if self.dismiss:
            self.root.after_cancel(self.dismiss)
            self.dismiss = None
        if self.session:
            self.session.cancel()
            self.session = None
        self.original = None
        if self.card:
            self.card.close()

    def close(self):
        self.closed = True
        if self.timer:
            self.root.after_cancel(self.timer)
            self.timer = None
        if self.hook:
            self.hook.close()
            self.hook = None
        self.cancel()
        if self.host.voice_review:
            self.host.voice_review.close()
        self.worker.close()
