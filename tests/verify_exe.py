"""Isolated integration check for the one-file V3.1.10 binary. No global mouse input.

Run: python tests/verify_exe.py path/to/exe
The per-run private copy also identifies the PyInstaller child process precisely.
"""

import ctypes as c
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from ctypes import wintypes as w
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from desktop_pet import TITLE, scale_at
from layer import Layer, _class_name, _declare, _find, _user

if TITLE != "雪庭闲记 · 鹤玉 V3.1" or not __debug__:
    raise RuntimeError("Run with V3.1 sources and assertions enabled.")
kernel = c.WinDLL("kernel32", use_last_error=True)
get_rect = _declare(_user, "GetWindowRect", w.BOOL, w.HWND, w.LPRECT)
get_pid = _declare(_user, "GetWindowThreadProcessId", w.DWORD, w.HWND, w.LPDWORD)
get_process = _declare(kernel, "OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
get_image = _declare(
    kernel, "QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, w.LPDWORD
)
close_process = _declare(kernel, "CloseHandle", w.BOOL, w.HANDLE)
send = _declare(
    _user,
    "SendMessageTimeoutW",
    c.c_ssize_t,
    w.HWND,
    w.UINT,
    w.WPARAM,
    w.LPARAM,
    w.UINT,
    w.UINT,
    c.POINTER(c.c_size_t),
)
key_state = _declare(_user, "GetAsyncKeyState", w.SHORT, w.INT)


def wait_until(condition, seconds=2):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        found = condition()
        if found:
            return found
        time.sleep(0.012)
    raise TimeoutError("Timed out waiting for " + condition.__name__)


def owner(hwnd):
    pid = w.DWORD()
    if not hwnd or not get_pid(hwnd, c.byref(pid)):
        return None
    process = get_process(0x1000, False, pid.value)
    if not process:
        return None
    try:
        path = c.create_unicode_buffer(32768)
        length = w.DWORD(len(path))
        if get_image(process, 0, path, c.byref(length)):
            return pid.value, Path(path.value).resolve()
    finally:
        close_process(process)


def rect(hwnd):
    r = w.RECT()
    if not get_rect(hwnd, c.byref(r)):
        raise c.WinError(c.get_last_error())
    return r.left, r.top, r.right - r.left, r.bottom - r.top


def xy(a, b):
    return ((int(b) & 65535) << 16) | (int(a) & 65535)


is_visible = _declare(_user, "IsWindowVisible", w.BOOL, w.HWND)
window_from = _declare(_user, "WindowFromPoint", w.HWND, w.POINT)
getstyle = _declare(_user, "GetWindowLongW", w.LONG, w.HWND, c.c_int)


def check(exe):
    if _find(_class_name, TITLE):
        raise RuntimeError("Close the user's copy before this isolated test")
    with tempfile.TemporaryDirectory(prefix="heyu31_check_") as dr:
        temp = Path(dr)
        private = temp / "鹤玉桌宠V3.1.10.exe"
        shutil.copyfile(exe, private)
        state = temp / "HeyuSnowCourt" / "pet_state_v31.json"
        state.parent.mkdir()
        state.write_text(
            json.dumps(
                dict(roam=False, bounce=True, sound=False, zoom=100, tricks=False, sleep_minutes=1)
            ),
            encoding="utf8",
        )
        env = dict(os.environ, LOCALAPPDATA=str(temp))
        env.pop("PYTHONPATH", None)

        def launch():
            return subprocess.Popen(
                [str(private)], env=env, cwd=temp, creationflags=subprocess.CREATE_NO_WINDOW
            )

        first = launch()
        hwnd = who = None

        def own():
            return (
                hwnd
                and who
                and who[1] == private
                and _find(_class_name, TITLE) == hwnd
                and owner(hwnd) == who
            )

        def msg(m, wp=0, lp=0):
            assert own()
            out = c.c_size_t()
            if not send(hwnd, m, wp, lp, 2, 2000, c.byref(out)):
                raise c.WinError(c.get_last_error())

        def start():
            assert key_state(1) >= 0 and key_state(2) >= 0
            r = rect(hwnd)
            x, y = r[2] // 2, r[3] // 2
            msg(0x201, 1, xy(x, y))
            return r[0] + x, r[1] + y

        def mouse(code, x, y):
            ax, ay, _, _ = rect(hwnd)
            msg(code, int(code == 0x200), xy(x - ax, y - ay))

        try:
            begin = time.monotonic()
            hwnd = wait_until(lambda: _find(_class_name, TITLE), 40)
            who = owner(hwnd)
            assert own(), who
            wait_until(lambda: is_visible(hwnd) and rect(hwnd)[2] > 35, 6)
            a = Layer.workarea(1, 1)
            style = getstyle(hwnd, -20)
            assert style & 0x08080088 == 0x08080088, hex(style)
            assert not style & 0x20
            print(
                "Standalone startup",
                round(time.monotonic() - begin, 2),
                who[0],
                hex(style),
                rect(hwnd),
                a,
                flush=True,
            )
            # Capture the opening greeting before grabbing the pet. A bubble
            # extends the transparent window and must not be counted as the
            # character's height in the star and rebound checks below.
            greeting = []
            until = time.perf_counter() + 3.70
            while time.perf_counter() < until:
                greeting.append(rect(hwnd))
                time.sleep(0.021)
            standing = rect(hwnd)
            print(
                "Wave with speech, then standing", max(r[3] for r in greeting), standing, flush=True
            )
            assert max(r[3] for r in greeting) > 1.09 * standing[3]
            sx, sy = start()
            time.sleep(0.08)
            l, t, w0, h0 = rect(hwnd)
            assert window_from(w.POINT(l + w0 // 2, t + h0 // 3)) == hwnd
            assert window_from(w.POINT(l + 1, t + 1)) != hwnd
            target_x = a[0] + (a[2] - a[0]) * 0.57
            target_y = a[3] - h0 * 1.41
            mouse(0x200, target_x, target_y)
            wait_until(lambda: abs(rect(hwnd)[0] + rect(hwnd)[2] / 2 - target_x) < h0 * 0.2)
            holding = set()
            deadline = time.monotonic() + 2.2
            while time.monotonic() < deadline:
                holding.add(rect(hwnd))
                time.sleep(0.024)
            assert len(holding) >= 8, holding
            print("Held panic in motion", len(holding), "distinct bounds", flush=True)
            # Establish a stationary hold in the release sampler, independent
            # of the order Windows coalesces earlier move events.
            for _ in range(6):
                mouse(0x200, target_x, target_y)
                time.sleep(0.024)
            print("Hold at", rect(hwnd), "goal", (target_x, target_y), flush=True)
            px, py, pw, ph = rect(hwnd)
            if abs(px + pw / 2 - target_x) > h0 * 0.25 or abs(py + ph / 2 - target_y) > h0 * 0.3:
                raise RuntimeError(
                    "Hold position changed during the test. Close other copies and leave the test pet untouched, or run tests/impact_loop.py."
                )
            mouse(0x202, target_x, target_y)
            samples = []
            until = time.monotonic() + 2.08
            while time.monotonic() < until:
                x, y, ww, hh = rect(hwnd)
                samples.append((x + ww // 2, y + hh))
                assert (
                    a[0] - 1 <= x and x + ww <= a[2] + 1 and a[1] - 1 <= y and y + hh <= a[3] + 1
                ), (x, y, ww, hh)
                time.sleep(0.012)
            print("Release trace", samples[::12], flush=True)
            hit = next(i for i, (_, b) in enumerate(samples) if b >= a[3] - 18)
            lift = a[3] - min(b for _, b in samples[hit:])
            assert abs(samples[-1][0] - target_x) < h0 * 0.2, samples[-1]
            assert 0.12 * h0 < lift < 0.4 * h0 and abs(samples[-1][1] - a[3]) < 12, (
                lift,
                samples[-1],
            )
            print("Slow drag released, gravity and rebound", hit, lift, samples[-1], flush=True)
            sx, sy = start()
            time.sleep(0.068)
            mouse(0x202, sx + h0 * 0.84, sy - 98)
            mark = time.monotonic()
            dots = []
            heights = []
            airborne_stars = []
            seated_thoughts = []
            # Multiple real sweeps and the complete sit/stand now play before idle.
            until = time.monotonic() + 13.5
            floor_visits = 0
            clear = False
            while time.monotonic() < until:
                x, y, ww, hh = rect(hwnd)
                dots.append((x + ww, y + hh))
                heights.append(hh)
                if y + hh < a[3] - 0.13 * h0:
                    clear = True
                elif clear and y + hh >= a[3] - 0.075 * h0:
                    floor_visits += 1
                    clear = False
                if y + hh < a[3] - h0 * 0.2 and hh > 1.085 * h0:
                    airborne_stars.append((ww, hh))
                if y + hh >= a[3] - 10 and ww > 1.10 * w0 and hh < h0 * 1.07:
                    seated_thoughts.append((ww, hh))
                assert (
                    a[0] - 1 <= x and x + ww <= a[2] + 1 and a[1] - 1 <= y and y + hh <= a[3] + 1
                ), (x, y, ww, hh)
                time.sleep(0.013)
            assert max(i for i, _ in dots) > a[2] - 60 and min(i for i, _ in dots) < max(
                i for i, _ in dots
            ) - 0.42 * (a[2] - a[0]), (max(dots), dots[-1])
            assert max(heights) > 1.08 * h0, (h0, max(heights))
            print(
                "Airborne stars, then seat with a thought",
                len(airborne_stars),
                len(seated_thoughts),
                flush=True,
            )
            assert airborne_stars and seated_thoughts
            print("Distinct floor arrivals", floor_visits, flush=True)
            assert floor_visits >= 3
            assert json.loads(state.read_text("utf8"))["rebound"] == "chain"
            assert abs(dots[-1][1] - a[3]) < 12, dots[-1]
            print(
                "Right wall, ground and orbiting stars",
                max(i for i, _ in dots),
                dots[-1],
                max(heights),
                flush=True,
            )
            assert json.loads(state.read_text("utf8"))["sound"] == False

            def status():
                print(
                    "Check state",
                    json.loads(state.read_text("utf8")),
                    rect(hwnd) if own() else "closed",
                    flush=True,
                )
                log = state.parent / "heyu31.log"
                if log.is_file():
                    print(log.read_text("utf-8")[-1200:], flush=True)

            status()
            msg(0x20A, 120 << 16, xy(sx, sy))
            try:
                wait_until(lambda: json.loads(state.read_text("utf8"))["zoom"] == 115, 2)
            finally:
                status()
            if "--sleep" in sys.argv:
                # One full minute on the native event loop, with a private profile.
                # A lying pose is uniquely wide and low. Turning lifts the knees
                # and face, then waking restores a tall silhouette.

                # A transient thought can also be wide and low. Require the
                # paired width and height of the actual pillow loop at 115%.
                from library import Library
                from settings import Layout

                lib = Library(ROOT / "src" / "assets")
                scale = Layout(a, scale_at(1, 1), 115, lib).scale
                pillow = lib["sleep"]
                sizes = {
                    (round(c.w * scale), round(c.h * scale))
                    for c in pillow.cells[pillow.loop_from :]
                }
                seen = set()

                def resting():
                    if not own():
                        raise RuntimeError("Test pet exited early")
                    l, t, wid, high = rect(hwnd)
                    stamp = int((time.monotonic() - mark) / 10)
                    matched = (wid, high) in sizes
                    if (stamp, matched) not in seen:
                        print(
                            "Sleep check",
                            round(time.monotonic() - mark, 2),
                            (l, t, wid, high),
                            matched,
                            flush=True,
                        )
                        seen.add((stamp, matched))
                    return matched

                wait_until(resting, 69)
                elapsed = time.monotonic() - mark
                assert 60 < elapsed < 69, elapsed
                time.sleep(1.8)
                assert resting()
                laid = rect(hwnd)[3]
                print("Asleep on pillow", round(elapsed, 2), rect(hwnd), flush=True)
                wait_until(lambda: rect(hwnd)[3] > laid + 8, 17)
                time.sleep(1.35)
                assert rect(hwnd)[2] > 1.2 * h0 and rect(hwnd)[3] > 0.98 * laid
                print("Rolled over, still in bed", rect(hwnd), flush=True)
                xx, yy = start()
                mouse(0x202, xx, yy)
                time.sleep(5.1)
                assert own() and rect(hwnd)[3] > 1.05 * h0 and rect(hwnd)[2] < 1.10 * h0, rect(hwnd)
                print("Click woke to standing", rect(hwnd), flush=True)
            sx, sy = start()
            mouse(0x202, sx, sy)
            width = []
            until = time.monotonic() + 2.45
            while time.monotonic() < until:
                width.append(rect(hwnd))
                time.sleep(0.03)
            assert len(set(width)) >= 5, len(set(width))
            print(
                "Click, resize, alpha hit target and transparent corner OK",
                len(set(width)),
                flush=True,
            )
            second = launch()
            assert second.wait(40) == 0
            assert own()
            wait_until(lambda: rect(hwnd)[0] > a[2] - 0.33 * (a[2] - a[0]))
            print("Single instance recall OK", flush=True)

        finally:
            if own():
                msg(0x10)
            first.wait(12)
        assert first.returncode == 0 and not _find(_class_name, TITLE)
        assert not (state.parent / "heyu31.log").exists()
        print("Exit and cleanup OK", json.loads(state.read_text("utf8")))


if __name__ == "__main__":
    check(Path(sys.argv[1]).resolve())
