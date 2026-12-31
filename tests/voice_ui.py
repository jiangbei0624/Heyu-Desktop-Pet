"""Real Windows UI, speech and reminders, with only offline synthetic input.
Run tests/sample_speech.ps1 first. Never sends mouse events or reads the microphone.
"""

import sys
import tempfile
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from unittest.mock import patch

from PIL import ImageGrab

sys.path.insert(0, str(Path(__file__).resolve().parent))
from companion_ui import app, base, click, require, text, wait
from voice_fixtures import Sample, fixtures

from memos import MemoBook
from sidekey import XDOWN, XUP, ButtonFilter
from voice import DEFAULT_KEY, Options
from voice_asr import VoiceError
from voice_session import VoiceWorker


class DummyShortcut:
    """Use the real ButtonFilter and real Tk pump, no system-wide input."""

    def __init__(self, number):
        self.filter = ButtonFilter(number)
        self.t = 0

    def tap(self, key):
        self.t += 1
        handled = self.filter.handle(XDOWN, key - 3, self.t)
        assert handled == self.filter.handle(XUP, key - 3, self.t + 0.05)
        return handled

    def take(self):
        if self.filter.pending.is_set():
            self.filter.pending.clear()
            return True
        return False

    def close(self):
        self.filter.pending.clear()


def test(tmp):
    assert (fixtures / "sample39.wav").exists(), "Run tests/sample_speech.ps1"

    def source():
        if ix == -2:
            raise VoiceError("无法打开默认麦克风，请检查 Windows 麦克风权限。")
        return Sample(ix, 0.006 if ix >= 0 else 0)

    def snap(win, name):
        wait(ui, 0.04)
        pic = ImageGrab.grab(window=win.winfo_id())
        assert pic.width == win.winfo_width()
        assert pic.getextrema()[0][1] - pic.getextrema()[0][0] > 120
        pic.save(base / "qa" / f"voice319_{name}.png")

    def stage(value):
        return flow.card and flow.card.stage == value

    ui = app.DesktopPet(profile=tmp / "pf.json", test=True)
    ui.cfg.options.update(sound=False, roam=False, tricks=False)
    ui.cfg.sleep_minutes = 0
    tools = ui.tools
    flow = tools.voice
    assert flow.worker.thread is None and flow.hook is None
    flow.worker = VoiceWorker(source=source)
    try:
        wait(ui)
        ui.panel.open(
            round(ui.player.x), round(ui.player.y), ui.player.layout.area, ui.player.layout.dpi
        )
        snap(ui.panel.win, "panel")
        assert flow.worker.thread is None
        for b in [4, 0, 5, DEFAULT_KEY]:
            ui.panel.choose(("voicekey", b))
            assert flow.key == b
        ui.panel.choose("voiceauto")
        assert Options(tmp / "voice_v1.json").auto == flow.auto
        if not flow.auto:
            ui.panel.choose("voiceauto")
        assert not tools.book.items
        ix = 1
        ui.panel.choose("voice")
        require(ui, lambda: flow.session and flow.session.heard)
        wait(ui, 0.20)
        snap(flow.card.win, "listen")
        require(ui, lambda: stage("decoding"), 7)
        snap(flow.card.win, "decoding")
        require(ui, lambda: stage("saved"), 9)
        snap(flow.card.win, "saved")
        (original,) = tools.book.items
        due = datetime.fromtimestamp(original.due)
        assert original.text == "去图书馆取书" and due.date() == date.today() + timedelta(days=1)
        assert (due.hour, due.minute) == (15, 30)
        click(ui, flow.card.surface, "edit")
        v = tools.voice_review
        snap(v.win, "edit")
        v.event.delete(0, "end")
        v.event.insert(0, "去图书馆借书")
        click(ui, v.view, "save")
        assert len(tools.book.items) == 1 and tools.book.items[0].text.endswith("借书")
        click(ui, flow.card.surface, "undo")
        assert tools.book.items == (original,)
        click(ui, flow.card.surface, "ok")
        print("Panel, model, listening, decode, auto-save, edit, undo OK", flush=True)
        tools.open_notes()
        snap(tools.notes.win, "notes")
        tools.notes.body.insert("1.0", "保留手动输入的这段草稿")
        draft = tools.notes.draft()
        ix = 0
        flow.toggle_auto()
        click(ui, tools.notes.speech, "voice")
        require(ui, lambda: tools.voice_review, 6)
        snap(tools.voice_review.win, "review")
        assert tools.book.items == (original,)
        click(ui, tools.voice_review.view, "save")
        assert len(tools.book.items) == 2 and tools.book.items[0].text == "喝水"
        click(ui, flow.card.surface, "undo")
        assert tools.book.items == (original,) and tools.notes.draft() == draft
        flow.toggle_auto()
        tools.notes.close()
        ix = 26
        flow.trigger()
        require(ui, lambda: tools.voice_review, 6)
        v = tools.voice_review
        snap(v.win, "ambiguous")
        assert v.event.get() == "拿快递" and not v.at.get()
        assert v.day.get() == str(date.today() + timedelta(days=1))
        click(ui, v.view, "save")
        assert tools.voice_review and flow.session is None and tools.book.items == (original,)
        ix = 27
        click(ui, v.view, "again")
        require(ui, lambda: tools.voice_review, 6)
        assert tools.voice_review.event.get() == "去开会"
        snap(tools.voice_review.win, "uncertain")
        click(ui, tools.voice_review.view, "cancel")
        print("No damage to drafts, manual mode, date-only, validation and retry OK", flush=True)
        ix = 17
        flow.trigger()
        require(ui, lambda: stage("message"))
        assert "取消" in text(flow.card.surface)
        ix = -1
        flow.trigger()
        require(ui, lambda: stage("message"))
        assert "没听到" in text(flow.card.surface)
        ix = -2
        click(ui, flow.card.surface, "retry")
        require(ui, lambda: stage("message"))
        assert "麦克风" in text(flow.card.surface)
        snap(flow.card.win, "error")
        ix = 4
        click(ui, flow.card.surface, "retry")
        require(ui, lambda: stage("listening"))
        click(ui, flow.card.surface, "cancel")
        assert flow.session is None and flow.card is None
        assert tools.book.items == (original,)
        print("Spoken cancel, silence, no device, retry and cancel during speech OK", flush=True)
        ui.perform("sleep")
        clip = ui.lib["sleep"]
        require(ui, lambda: ui.player.asleep, clip.loop_from / clip.fps + 3)
        flow.hook = key = DummyShortcut(flow.key)
        flow.schedule()
        assert not key.tap(9 - flow.key)
        wait(ui, 0.12)
        assert not flow.card and ui.player.asleep
        ix = 20
        assert key.tap(flow.key)
        require(ui, lambda: flow.session and flow.session.heard)
        assert not ui.player.asleep
        s = flow.session
        require(ui, lambda: s.seconds >= 2.2 or stage("saved") or stage("decoding"))
        if stage("listening"):
            assert key.tap(flow.key)
            require(ui, lambda: s.finished.is_set())
        require(ui, lambda: stage("saved"))
        item = tools.book.items[0]
        assert item.text == "喝水" and 9.5 < item.due - s.ended <= 11
        snap(flow.card.win, "tenseconds")
        print("Side-key event wakes sleeping pet. Timer scheduled for 10 seconds", flush=True)
        require(ui, lambda: tools.alert, 13)
        delay = time.time() - item.due
        assert 0 <= delay < 1.50 and tools.alert.current == item
        snap(tools.alert.win, "alert")
        assert not flow.card
        ix = 4
        key.tap(flow.key)
        require(ui, lambda: stage("listening"))
        a = tools.alert.win
        c = flow.card.win

        def bounds(w):
            x, y = w.winfo_rootx(), w.winfo_rooty()
            return x, y, x + w.winfo_width(), y + w.winfo_height()

        l, t, r, b = bounds(a)
        L, T, R, B = bounds(c)
        assert r <= L or R <= l or b <= T or B <= t, (bounds(a), bounds(c))
        flow.set_key(0)
        assert flow.card is None and flow.hook is None and flow.session is None
        click(ui, tools.alert.v, "done")
        assert not tools.alert and tools.book.find(item.id).done
        print(
            "Alert fired and acknowledged, delay",
            round(delay, 3),
            "s. Disjoint cards and side-key disable OK",
            flush=True,
        )
        ix = 0
        flow.trigger()
        require(ui, lambda: stage("saved"))
        new = tools.book.items[0]
        tools.book.save("手动修改过的内容", new.due, new.id)
        click(ui, flow.card.surface, "undo")
        assert tools.book.find(new.id).text == "手动修改过的内容"
        flow.cancel()
        ix = 1
        flow.trigger()
        require(ui, lambda: stage("listening"))
    finally:
        if not ui.closing:
            ui.quit()
    assert not flow.worker.thread.is_alive()
    assert not list(tmp.rglob("*.wav"))
    book = MemoBook(tmp / "memos_v1.sqlite3")
    assert len(book.items) == 3 and book.find(item.id).done
    book.close()
    assert Options(tmp / "voice_v1.json").key == 0
    print("Conflicting update, shutdown during speech and persisted settings/data OK")
    print("PASS voice")


if __name__ == "__main__":
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch("win_microphone.audio_api", side_effect=AssertionError("No microphone permitted")),
    ):
        test(Path(tmp))
