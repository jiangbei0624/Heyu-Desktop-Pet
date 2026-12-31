"""Local one-shot reminders. No network, tasks, services or background process."""

import re
import sqlite3
import time
import unicodedata
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

MAX_TEXT = 180
MAX_EPOCH = 32503680000


class MemoError(Exception):
    """User-facing validation or file error, never includes a note's contents."""


def note_text(value):
    if not isinstance(value, str):
        raise MemoError("写点想记下的事情吧。")
    value = value.strip().replace("\r\n", "\n").replace("\r", "\n")
    if not value:
        raise MemoError("写点想记下的事情吧。")
    if len(value) > MAX_TEXT:
        raise MemoError(f"一条备忘最多 {MAX_TEXT} 个字。")
    if any(unicodedata.category(c) in ("Cc", "Cs") and c not in "\n\t" for c in value):
        raise MemoError("内容中含有无法显示的字符，请检查后再保存。")
    return value


def parse_local(day, at, now):
    """Accept the local civil time printed in the editor. Reject DST gaps."""
    day = unicodedata.normalize("NFKC", day.strip()).replace("/", "-")
    at = unicodedata.normalize("NFKC", at.strip())
    if not re.fullmatch(r"[0-9]{4}-[0-9]{1,2}-[0-9]{1,2}", day):
        raise MemoError("日期请按 年-月-日 填写，例如 2027-01-05。")
    if not re.fullmatch(r"[0-9]{1,2}:[0-9]{2}(:[0-9]{2})?", at):
        raise MemoError("时间请用 24 小时制，例如 09:30 或 09:30:15。")
    try:
        value = datetime(*map(int, day.split("-")), *map(int, at.split(":")))
        stamp = int(value.timestamp())
        if stamp < 0 or stamp >= MAX_EPOCH or datetime.fromtimestamp(stamp) != value:
            raise ValueError
    except (ValueError, OSError, OverflowError):
        raise MemoError("这个日期或时间无效，请检查月份、日期和时分。") from None
    if stamp <= now:
        raise MemoError("这个时间已经过了，选一个将来的时间吧。")
    return stamp


def format_time(stamp, full=False):
    if stamp is None:
        return "未设提醒"
    t = datetime.fromtimestamp(stamp)
    return t.strftime(("%Y-%m-%d" if full else "%m/%d") + " %H:%M" + (":%S" if t.second else ""))


@dataclass(frozen=True, slots=True)
class Memo:
    id: int
    text: str
    due: int | None
    done: bool


class MemoBook:
    """The UI owns one connection. An unacknowledged due item stays pending across restarts."""

    def __init__(self, path: Path | None, now=time.time):
        self.path = path
        self.now = now
        self.db = None
        self.error = ""
        self.items = ()
        self.timed = ()
        # Leave the user's profile untouched until the first saved memo.
        if self.path is not None:
            try:
                if self.path.exists():
                    self._open()
                    self._reload()
            except (sqlite3.Error, OSError, TypeError, ValueError, OverflowError, MemoError):
                self.error = "暂时无法读取本地备忘录，原文件已保留。"
                self.close()

    def _open(self):
        if self.error:
            raise MemoError(self.error)
        if self.db is None:
            if self.path is not None:
                self.path.parent.mkdir(parents=True, exist_ok=True)
            self.db = sqlite3.connect(
                self.path if self.path is not None else ":memory:", timeout=0.25
            )
            self.db.execute("PRAGMA trusted_schema=OFF")
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS memos (id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL, due INTEGER, done INTEGER NOT NULL DEFAULT 0 CHECK(done IN (0,1)))"
            )
        return self.db

    def _reload(self):
        rows = []
        for key, text, stamp, done in self.db.execute(
            "SELECT id,body,due,done FROM memos ORDER BY done, due IS NULL, due, id DESC"
        ):
            if type(key) is not int or done not in (0, 1):
                raise ValueError
            if stamp is not None:
                if type(stamp) is not int or not 0 <= stamp < MAX_EPOCH:
                    raise ValueError
                datetime.fromtimestamp(stamp)
            rows.append(Memo(key, note_text(text), stamp, bool(done)))
        self.items = tuple(rows)
        self.timed = tuple(r for r in rows if not r.done and r.due is not None)

    def ready(self, now=None):
        now = self.now() if now is None else now
        if not self.timed or self.timed[0].due > now:
            return ()
        return tuple(r for r in self.timed if r.due <= now)

    def find(self, key):
        return next((item for item in self.items if item.id == key), None)

    def _write(self, sql, parameters):
        try:
            db = self._open()
            with db:
                cursor = db.execute(sql, parameters)
                if cursor.rowcount != 1:
                    raise MemoError("这条备忘已经移除，请重新选择。")
            self._reload()
            return cursor.lastrowid
        except (OSError, sqlite3.Error, ValueError, TypeError, OverflowError):
            raise MemoError("本地备忘录写入失败，请检查磁盘空间和文件权限。") from None

    def save(self, text, due=None, key=None):
        text = note_text(text)
        if due is not None and (type(due) is not int or not self.now() < due < MAX_EPOCH):
            raise MemoError("请设置将来的提醒时间。")
        if key is None:
            key = self._write("INSERT INTO memos(body,due) VALUES(?,?)", (text, due))
        else:
            self._write("UPDATE memos SET body=?,due=?,done=0 WHERE id=?", (text, due, key))
        return self.find(key)

    def snooze(self, key, minutes=5):
        if type(minutes) is not int or not 1 <= minutes <= 1440:
            raise MemoError("稍后提醒的时间无效。")
        due = int(self.now()) + 60 * minutes
        self._write("UPDATE memos SET due=? WHERE id=? AND done=0", (due, key))
        return self.find(key)

    def complete(self, key):
        self._write("UPDATE memos SET done=1 WHERE id=?", (key,))

    def delete(self, key):
        self._write("DELETE FROM memos WHERE id=?", (key,))

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None
