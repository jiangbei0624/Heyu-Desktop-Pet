"""Heyu V3.1.10 · Snow Court. Windows desktop host.
Window and input lineage: chenthreegold/deepseek-whale-pet (MIT, see LICENSE).
"""

import ctypes as C
import os
import sys
import tkinter as tk
import traceback
from ctypes import wintypes as W
from pathlib import Path
from time import perf_counter as clock

from audio import ClickSound
from companion import Companion
from engine import Player
from gestures import Gestures
from layer import Layer, recall
from library import Library
from panel import Panel
from rebound import PROFILES
from renderer import Frames
from settings import RATIOS, SLEEP_MINUTES, Layout, Settings
from tray import Tray

ROOT = Path(__file__).resolve().parent
APP = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else ROOT
PROFILE = Path(os.getenv("LOCALAPPDATA") or APP) / "HeyuSnowCourt"
STATE = PROFILE / "pet_state_v31.json"
TITLE = "雪庭闲记 · 鹤玉 V3.1"
USER = C.windll.user32
try:
    USER.SetProcessDpiAwarenessContext(C.c_void_p(-4))
except (AttributeError, OSError):
    try:
        C.windll.shcore.SetProcessDpiAwareness(2)
    except (AttributeError, OSError):
        USER.SetProcessDPIAware()


def scale_at(x, y):
    try:
        USER.MonitorFromPoint.restype = W.HMONITOR
        m = USER.MonitorFromPoint(W.POINT(round(x), round(y)), 2)
        dx = W.UINT(96)
        dy = W.UINT(96)
        if C.windll.shcore.GetDpiForMonitor(W.HMONITOR(m), 0, C.byref(dx), C.byref(dy)) == 0:
            return max(0.75, min(3, dx.value / 96.0))
    except (AttributeError, OSError):
        pass
    return getattr(USER, "GetDpiForSystem", lambda: 96)() / 96.0


class DesktopPet:
    def __init__(self, lib=None, profile=STATE, test=False):
        self.test = test
        self.error = None
        self.closing = self.hidden = False
        self.last_panel_close = -10.0
        self.hidden_at = None
        self.saving = self.timer = None
        self.cfg = Settings(profile)
        self.lib = (
            lib
            if lib is not None
            else Library(ROOT / "assets", APP / "actions" if not test else None)
        )
        self.frames = Frames(self.lib)
        self.sound = ClickSound(ROOT / "sounds" / "click.wav")
        self.input = Gestures()
        self.tray = None
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.report_callback_exception = self.on_error
        self.layer = Layer(self.root, TITLE + (" · 自检" if test else ""), self.route)
        self.panel = Panel(self)
        try:
            self.tray = Tray(
                self.root, ROOT / "assets" / "heyu.ico", TITLE + ".10  ·  右键菜单", self.tray_event
            )
        except OSError:
            pass
        initial = self.cfg.anchor or (1, 1)
        layout = self.layout(*initial)
        self.player = p = Player(self.lib, layout, clock())
        p.rebound = self.cfg.rebound
        if self.cfg.anchor:
            x, y = self.cfg.anchor
            l, t, r, b = layout.area
            if l <= x <= r and t <= y <= b:
                p.x, p.y = layout.clamp(x, y)
                if self.cfg.options["bounce"]:
                    p.y = layout.floor
        self.stable = p.x, p.y
        self.clock_period = False
        try:
            self.clock_period = C.windll.winmm.timeBeginPeriod(1) == 0
        except (OSError, AttributeError):
            pass
        p.set_clip("wave", clock())
        self.tools = Companion(self, Path(profile).parent if profile is not None else None)
        self.timer = self.root.after(1, self.tick)

    def layout(self, x, y):
        return Layout(self.layer.workarea(x, y), scale_at(x, y), self.cfg.zoom, self.lib)

    def on_error(self, typ, error, tb):
        self.error = "".join(traceback.format_exception(typ, error, tb))
        self.root.after_idle(self.quit)

    def save(self):
        self.saving = None
        p = self.player
        if not p.dragging and not p.airborne:
            self.stable = p.x, p.y
        self.cfg.save(*self.stable)
        p.dirty = False

    def save_soon(self):
        self.player.dirty = False
        if self.saving:
            self.root.after_cancel(self.saving)
        self.saving = self.root.after(250, self.save)

    def draw(self):
        if self.hidden or self.closing:
            return
        try:
            self.frames.show(self.player, self.layer)
        except (ValueError, OSError):
            if self.player.current.path.parent == ROOT / "assets":
                raise
            self.lib.rejected.append(self.player.key)
            self.player.play("idle", clock())
            self.frames.show(self.player, self.layer)

    def tick(self):
        self.timer = None
        if self.closing:
            return
        if self.panel.win or self.hidden or (self.input.down and not self.input.dragging):
            self.timer = self.root.after(40 if not self.hidden else 160, self.tick)
            return
        p = self.player
        p.advance(
            clock(),
            self.cfg.options["roam"],
            tricks=self.cfg.options["tricks"],
            sleep_minutes=self.cfg.sleep_minutes,
        )
        self.draw()
        if p.dirty:
            self.save_soon()
        self.timer = self.root.after(p.next_ms(clock()), self.tick)

    def refresh(self):
        if self.closing:
            return
        if self.timer:
            self.root.after_cancel(self.timer)
        self.timer = self.root.after(1, self.tick)

    def perform(self, key):
        if self.hidden:
            self.toggle_visible()
        self.player.play(key, clock())
        self.refresh()

    def click_action(self, key):
        if self.cfg.options["sound"]:
            self.sound.play()
        self.perform(key)

    def random_action(self):
        if self.hidden:
            self.toggle_visible()
        if self.cfg.options["sound"]:
            self.sound.play()
        self.player.tap(clock())
        self.refresh()

    def set_rebound(self, key):
        if key not in PROFILES:
            return
        # Existing flights keep their own response until the next release.
        self.cfg.rebound = self.player.rebound = key
        self.save_soon()

    def set_sleep_delay(self, minutes):
        if minutes not in SLEEP_MINUTES:
            return
        self.cfg.sleep_minutes = minutes
        self.save_soon()
        self.refresh()

    def toggle(self, key):
        p = self.player
        self.cfg.options[key] = not self.cfg.options[key]
        on = self.cfg.options[key]
        if key == "bounce":
            if not on and p.airborne:
                p.drop(0, 0, clock(), False)
            if on and p.y < p.layout.floor - 1:
                p.drop(0, 0, clock(), True)
        if key == "tricks" and on:
            p.routine.pose_due = clock() + p.rng.uniform(6, 13)
        if key == "roam":
            if not on and p.current.kind == "step":
                p.play("idle", clock())
            if on:
                p.roam_due = clock() + p.rng.uniform(6, 13)
        self.save_soon()
        self.refresh()

    def zoom(self, delta):
        z = RATIOS.index(self.cfg.zoom)
        target = RATIOS[max(0, min(len(RATIOS) - 1, z + delta))]
        if target == self.cfg.zoom:
            return
        self.cfg.zoom = target
        p = self.player
        p.switch_layout(self.layout(p.x, p.y - p.layout.height / 2), clock())
        self.frames.invalidate()
        self.draw()
        self.save_soon()

    def home(self):
        if self.hidden:
            self.toggle_visible()
        p = self.player
        p.layout = self.layout(1, 1)
        p.home(clock())
        self.frames.invalidate()
        if not p.in_sleep_sequence:
            self.perform("wave")
        else:
            self.refresh()

    def toggle_visible(self):
        if not self.tray:
            return
        now = clock()
        if not self.hidden:
            self.layer.hide()
            self.hidden_at = now
        else:
            self.player.pause_for(now - self.hidden_at)
            self.frames.invalidate()
        self.hidden = not self.hidden
        self.refresh()

    def open_menu(self, x, y):
        if clock() - self.last_panel_close < 0.11:
            return
        self.panel.open(x, y, self.layer.workarea(x, y), scale_at(x, y))

    def tray_event(self, event, x, y):
        if self.closing or self.input.down:
            return
        if event == "menu":
            self.open_menu(x, y)
        else:
            self.panel.close()
            if self.hidden:
                self.toggle_visible()
            else:
                self.home()

    def move(self, x, y, t):
        p = self.player
        coords = self.input.move(x, y, t)
        if coords is None:
            return
        newarea = self.layer.workarea(x, y)
        if newarea != p.layout.area:
            p.switch_layout(self.layout(x, y), t, False)
        p.drag(*coords, t, bounce=self.cfg.options["bounce"])
        self.draw()

    def route(self, kind, x, y, delta=0):
        self.handle(kind, x, y, self.layer.event_time, delta)

    def handle(self, kind, x, y, t, delta=0):
        p = self.player
        if self.closing:
            return
        if kind == "close":
            self.quit()
            return
        if kind == "recall":
            self.panel.close()
            self.home()
            return
        if kind == "display" and not self.input.down:
            self.panel.close()
            p.switch_layout(self.layout(p.x, p.y - p.layout.height * 0.5), clock())
            self.frames.invalidate()
            self.save_soon()
            return
        if self.hidden:
            return
        if kind == "menu" and not self.input.down:
            self.open_menu(x, y)
            return
        if self.panel.win:
            if kind == "press":
                self.panel.close()
            return
        if kind == "press":
            self.input.press(x, y, t, *p.actor, p.layout.dpi)
        elif kind == "move" and self.input.down:
            self.move(x, y, t)
        elif kind == "release" and self.input.down:
            self.move(x, y, t)
            event, velocity = self.input.release(t, p.layout.height, p.throw_preset)
            if event == "drop":
                p.drop(*velocity, t, self.cfg.options["bounce"])
                self.refresh()
            else:
                self.random_action()
        elif kind == "wheel" and delta and not self.input.down:
            self.zoom(1 if delta > 0 else -1)

    def quit(self):
        if self.closing:
            return
        self.closing = True
        self.tools.close()
        self.panel.close()
        for task in (self.timer, self.saving):
            if task is not None:
                self.root.after_cancel(task)
        self.timer = self.saving = None
        self.save()
        self.sound.close()
        if self.tray:
            self.tray.close()
        self.layer.close()
        self.frames.close()
        if self.clock_period:
            C.windll.winmm.timeEndPeriod(1)
        self.root.destroy()

    def run(self):
        self.root.mainloop()
        if self.error:
            raise RuntimeError(self.error)


def lock_name():
    """Match FindWindow's desktop scope. Retain the V3.1 mutex on the usual desktop."""
    key = "Local\\Heyu.SnowCourt.31.82419"
    get_desktop = USER.GetThreadDesktop
    get_desktop.argtypes = [W.DWORD]
    get_desktop.restype = W.HANDLE
    desk = get_desktop(C.windll.kernel32.GetCurrentThreadId())
    name = C.create_unicode_buffer(256)
    used = W.DWORD()
    if desk and USER.GetUserObjectInformationW(
        W.HANDLE(desk), 2, name, C.sizeof(name), C.byref(used)
    ):
        suffix = name.value.casefold()
        if suffix and suffix != "default":
            return key + "." + suffix
    return key


def main():
    if recall(TITLE):
        return
    # Two simultaneous one-file launches may both finish unpacking before WM_CREATE.
    kernel = C.windll.kernel32
    kernel.CreateMutexW.restype = W.HANDLE
    lock = kernel.CreateMutexW(None, False, lock_name())
    if lock and kernel.GetLastError() == 183:
        recall(TITLE)
        kernel.CloseHandle(W.HANDLE(lock))
        return
    try:
        DesktopPet().run()
    finally:
        if lock:
            kernel.CloseHandle(W.HANDLE(lock))


if __name__ == "__main__":
    try:
        main()
    except Exception:
        try:
            PROFILE.mkdir(parents=True, exist_ok=True)
            (PROFILE / "heyu31.log").write_text(traceback.format_exc(), encoding="utf8")
        except OSError:
            pass
        USER.MessageBoxW(
            None,
            "鹤玉未能正常运行。错误详情保存在 %LOCALAPPDATA%\\HeyuSnowCourt\\heyu31.log。",
            TITLE,
            16,
        )
        raise
