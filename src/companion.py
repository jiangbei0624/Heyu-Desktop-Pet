"""Wire the utility windows and voice entry to Tk, independently of the animation clock."""

from memo_view import MemoSheet
from memos import MemoBook
from reminder_card import Alarm
from voice import Voice
from weather_view import WeatherSheet


class Companion:
    def __init__(self, ui, folder):
        self.ui = ui
        self.cache = folder / "weather_v1.json" if folder is not None else None
        self.book = MemoBook(folder / "memos_v1.sqlite3" if folder is not None else None)
        self.notes = self.weather = self.alert = None
        self.timer = None
        self.ready = ()
        self.voice = Voice(self, folder)
        if self.book.timed:
            self.timer = ui.root.after(250, self.tick)

    def open_weather(self):
        if not self.weather:
            self.weather = WeatherSheet(self)
        else:
            self.weather.show(self.weather.entry)
            self.weather.entry.selection_range(0, "end")

    def open_notes(self):
        if not self.notes:
            self.notes = MemoSheet(self)
        else:
            self.notes.show(self.notes.body)

    def changed(self):
        if self.timer:
            self.ui.root.after_cancel(self.timer)
            self.timer = None
        self.tick(force=True)

    def tick(self, force=False):
        self.timer = None
        if self.ui.closing:
            return
        now = self.book.now()
        ready = self.book.ready(now)
        if ready != self.ready:
            fresh = any(item not in self.ready for item in ready)
            self.ready = ready
            if ready:
                if self.alert:
                    self.alert.configure(ready)
                else:
                    self.alert = Alarm(self, ready)
                if fresh and self.ui.cfg.options["sound"]:
                    self.ui.sound.play()
            elif self.alert:
                self.alert.close()
            force = True
        if force and self.notes:
            self.notes.redraw()
        # Periodically resample wall time, including after suspend and clock changes.
        # Leave no idle timer at all when there are no scheduled notes.
        if self.book.timed:
            remaining = self.book.timed[len(ready) :]
            wait = min(1.0, remaining[0].due - now) if remaining else 1.0
            self.timer = self.ui.root.after(max(25, round(1000 * wait)), self.tick)

    def close(self):
        self.voice.close()
        if self.timer:
            self.ui.root.after_cancel(self.timer)
            self.timer = None
        for sheet in (self.weather, self.notes, self.alert):
            if sheet:
                sheet.close()
        self.book.close()
