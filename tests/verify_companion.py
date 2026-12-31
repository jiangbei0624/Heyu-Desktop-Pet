"""Exercise the packaged Windows program in a throwaway profile, with live weather.
Only this temporary EXE's windows receive messages; no global input or clipboard.
Close any other V3.1 process first. Uses a temporary local note, never a real profile.
"""

import ctypes as c
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes as wt
from pathlib import Path

from PIL import ImageGrab

base = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(base / "tests"), str(base / "src")]
from verify_exe import (
    TITLE,
    _class_name,
    _declare,
    _find,
    _user,
    getstyle,
    is_visible,
    owner,
    rect,
    send,
    wait_until,
    xy,
)

from memos import MemoBook
from weather import read_cache

child_get = _declare(_user, "GetWindow", wt.HWND, wt.HWND, wt.UINT)
qa = base / "qa"
qa.mkdir(exist_ok=True)


def main(exe):
    if _find(_class_name, TITLE):
        raise RuntimeError("Close other V3.1 copies first")
    with tempfile.TemporaryDirectory(prefix="heyu_release_tools_") as folder:
        private = Path(folder) / "鹤玉桌宠V3.1.10.exe"
        shutil.copyfile(exe, private)
        profile = Path(folder) / "HeyuSnowCourt"
        profile.mkdir()
        state = profile / "pet_state_v31.json"
        state.write_text(
            json.dumps(dict(zoom=100, roam=False, tricks=False, sound=False, sleep_minutes=0)),
            "utf8",
        )
        db = profile / "memos_v1.sqlite3"
        cache = profile / "weather_v1.json"
        book = MemoBook(db)
        note_text = "休息一下，起来活动活动。"
        second = book.save("把预约的书放进背包。")
        book.close()
        env = dict(os.environ, LOCALAPPDATA=folder)
        env.pop("PYTHONPATH", None)
        proc = subprocess.Popen(
            [str(private)], cwd=folder, env=env, creationflags=subprocess.CREATE_NO_WINDOW
        )
        who = layer = None

        def own(h):
            return h and who and owner(h) == who and who[1] == private

        def window(name):
            hwnd = _find(None, "鹤玉 · " + name)
            return hwnd if own(hwnd) and is_visible(hwnd) else None

        def msg(h, m, w=0, l=0):
            assert own(h), ("unowned window", h)
            out = c.c_size_t()
            if not send(h, m, w, l, 2, 2500, c.byref(out)):
                raise c.WinError(c.get_last_error())

        def content(h):
            w = child_get(h, 5)
            assert own(w)
            return w

        def snap(h, name):
            time.sleep(0.13)
            widget = content(h)
            pic = ImageGrab.grab(window=widget)
            assert min(pic.size) > 180 and pic.getextrema()[0][1] - pic.getextrema()[0][0] > 90
            pic.save(qa / ("release319_" + name + ".png"))

        def focused_editor_control(h, x, y):
            # Visibility precedes Tk FocusIn. Wait for the green focus edge in
            # this test window only, so no Tab is sent before the editor is ready.
            pic = ImageGrab.grab(window=content(h)).convert("RGB")
            u, v = round(x * pic.width / 492), round(y * pic.height / 650)
            return any(
                r < 105 and g - r > 20 and g - b > 10
                for r, g, b in pic.crop((u - 1, v - 2, u + 4, v + 3)).get_flattened_data()
            )

        def keys(h, codes, *, dismisses=False):
            target = content(h)
            for i, code in enumerate(codes):
                msg(target, 0x100, code, 1)
                # A panel handles Return/Escape on key-down and destroys its HWND.
                # These are local messages, not physical keys. Don't dispatch a
                # synthetic release to a stale or potentially reused handle.
                if dismisses and i == len(codes) - 1:
                    assert code in (13, 27)
                    wait_until(lambda: not own(h), 4)
                    return
                msg(target, 0x101, code, 0xC0000001)
                time.sleep(0.045)

        def type_text(h, chars):
            for ch in chars:
                msg(content(h), 0x102, ord(ch), 1)
                time.sleep(0.016)
            time.sleep(0.095)

        def menu(kind):
            time.sleep(0.23)
            _, _, w, h = rect(layer)
            msg(layer, 0x205, 0, xy(w // 2, h // 2))
            panel = wait_until(lambda: window("控制面板"), 4)
            snap(panel, "panel")
            keys(panel, [9, 37, 37, 13] if kind == "查天气" else [9, 37, 13], dismisses=True)
            return wait_until(lambda: window(kind), 4)

        def settings():
            # Target only the three side-button selectors and the auto-save switch
            # on the temporary panel. Never send any input to a live microphone.
            _, _, width, height = rect(layer)
            msg(layer, 0x205, 0, xy(width // 2, height // 2))
            panel = wait_until(lambda: window("控制面板"), 4)
            snap(panel, "voice_on")
            canvas = child_get(content(panel), 5)
            assert own(canvas)
            _, _, w, h = rect(canvas)
            assert abs(w / h - 468 / 704) < 0.01, (w, h)
            path = profile / "voice_v1.json"

            def choose(x, button, auto):
                assert x in (191, 251, 302, 422)
                # A non-interactive desktop has no real mouse capture. Navigate via
                # the panel's keyboard controls and verify highlight before Enter.
                left = {191: 6, 251: 5, 302: 4, 422: 3}[x]
                keys(panel, [9] + [37] * left)
                pic = ImageGrab.grab(window=content(panel)).convert("RGB")
                target = pic.getpixel((round(w * x / 468), round(h * 627 / 704)))
                expected = (241, 235, 230) if x == 422 else (251, 229, 223)
                if target != expected:
                    snap(panel, "debug_key")
                    raise AssertionError((x, target, expected))
                keys(panel, [13])
                wait_until(
                    lambda: (
                        path.is_file()
                        and json.loads(path.read_text("utf8")) == {"auto": auto, "button": button}
                    ),
                    3,
                )
                assert not window("语音提醒")

            choose(191, 4, True)
            choose(422, 4, False)
            snap(panel, "voice_4")
            choose(302, 0, False)
            snap(panel, "voice_off")
            choose(251, 5, False)
            choose(422, 5, True)
            keys(panel, [27], dismisses=True)
            wait_until(lambda: not window("控制面板"), 3)
            print("Packaged side key 4, disabled, 5 and auto-save switches OK", flush=True)

        def row(key):
            dbh = sqlite3.connect(db, timeout=0.6)
            try:
                return dbh.execute("SELECT due,done FROM memos WHERE id=?", (key,)).fetchone()
            finally:
                dbh.close()

        try:
            layer = wait_until(lambda: _find(_class_name, TITLE), 40)
            who = owner(layer)
            assert own(layer)
            wait_until(lambda: is_visible(layer) and rect(layer)[2] > 35, 4)
            print("Isolated release", who[0], private.name, flush=True)
            assert not cache.exists()
            settings()
            h = menu("查天气")
            snap(h, "search")
            type_text(h, "杭州")
            keys(h, [13])
            wait_until(lambda: cache.is_file(), 24)
            report = read_cache(cache)
            assert report.place.name == "杭州市" and len(report.days) == 3
            print("Packaged app live HTTPS OK", report.place.label, report.observed, flush=True)
            snap(h, "weather")
            n = menu("备忘提醒")
            snap(n, "notepad")
            assert window("查天气") == h
            msg(h, 0x10)
            wait_until(lambda: not window("查天气"), 4)
            type_text(n, note_text)
            # From the body, tab through the date and time to the one-minute preset.
            keys(n, [9] * 3 + [13])
            snap(n, "editor")
            # Next three presets, two tabs, one existing row, mode and save.
            keys(n, [9] * 10 + [13])

            def new_note():
                dbh = sqlite3.connect(db, timeout=0.5)
                try:
                    return dbh.execute("SELECT id FROM memos WHERE body=?", (note_text,)).fetchone()
                finally:
                    dbh.close()

            note_id = wait_until(new_note, 3)[0]
            stamp, done = row(note_id)
            assert not done and 56 <= stamp - time.time() <= 61.2
            assert row(second.id) == (None, 0)
            snap(n, "saved")
            msg(n, 0x10)
            wait_until(lambda: not window("备忘提醒"), 4)
            print(
                "Saved one-minute preset in native note editor. No utility window left open.",
                flush=True,
            )
            h = wait_until(lambda: window("到点提醒"), 66)
            latency = time.time() - stamp
            assert -0.02 <= latency < 1.6 and getstyle(h, -20) & 0x08000008 == 0x08000008, latency
            snap(h, "alert")
            # The alert deliberately does not accept keyboard focus. Finish the
            # same item from the keyboard-accessible list, then inspect both.
            n = menu("备忘提醒")
            snap(n, "reopened")
            wait_until(lambda: focused_editor_control(n, 23, 130), 4)
            keys(n, [9] * 10)
            wait_until(lambda: focused_editor_control(n, 341, 417), 4)
            snap(n, "ready_to_finish")
            keys(n, [13])
            wait_until(lambda: row(note_id)[1] == 1 and not window("到点提醒"), 4)
            assert row(second.id) == (None, 0)
            print(
                "Packaged alert acknowledged, delay",
                round(latency, 3),
                "seconds; other memo unchanged",
                flush=True,
            )
        except Exception:
            for tag, caption in [
                ("weather", "查天气"),
                ("notes", "备忘提醒"),
                ("panel", "控制面板"),
                ("alert", "到点提醒"),
            ]:
                if window(caption):
                    snap(window(caption), "debug_" + tag)
            if (profile / "heyu31.log").exists():
                print((profile / "heyu31.log").read_text("utf8")[-1300:])
            raise
        finally:
            if own(layer):
                msg(layer, 0x10)
            proc.wait(14)
        assert proc.returncode == 0 and not _find(_class_name, TITLE)
        assert not (profile / "heyu31.log").is_file()
        print("Packaged utilities PASS")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
