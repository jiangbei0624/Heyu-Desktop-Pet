"""Exercise the unchanged DesktopPet timer and input loop without touching a visible pet.

The native tray and desktop surface are replaced by a memory sink. Player, gestures,
timers, asset decoding, composition, alpha and settings use the shipping modules.
"""

import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter as clock
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
import desktop_pet as app
from reactions import (
    RECOVER,
    SEATED,
    SIT_FPS,
    SIT_LENGTH,
    SWAY_END,
    SWAY_START,
    TOUCH_FRAMES,
)


class MemoryLayer:
    def __init__(self, root, title, callback):
        self.count = 0
        self.closed = False

    @staticmethod
    def workarea(x, y):
        return (0, 0, 1920, 1032)

    def move(self, x, y):
        self.bounds = (x, y, self.w, self.h)
        assert x >= 0 and y >= 0 and x + self.w <= 1920 and y + self.h <= 1032, self.bounds

    def show(self, data, w, h, x, y):
        self.count += 1
        self.w, self.h = w, h
        self.move(x, y)
        assert len(data) == w * h * 4 and data[3] == 0

    def close(self):
        self.closed = True


def test():
    with (
        TemporaryDirectory() as temp,
        patch.object(app, "Layer", MemoryLayer),
        patch.object(app, "Tray", lambda *args: None),
        patch.object(app, "scale_at", lambda x, y: 1),
    ):
        cfg = Path(temp) / "pet.json"
        cfg.write_text(
            json.dumps(
                dict(zoom=90, sleep_minutes=1, sound=False, roam=False, tricks=False, bounce=True)
            ),
            encoding="utf8",
        )
        ui = app.DesktopPet(profile=cfg, test=True)
        p = ui.player
        start = clock()
        preset = "spring" if "--spring" in sys.argv else "chain"
        ui.set_rebound(preset)
        times = {}
        flights = []
        seen = []
        presented = {}
        # Record the frames that reached the display sink, not a sampling
        # timer's estimate of which indices should have been visible.
        show = ui.layer.show

        def track(*args):
            show(*args)
            if p.key == "situp" and SWAY_START <= p.frame.index <= SWAY_END:
                presented[p.frame.index] = clock()

        ui.layer.show = track
        previous = None
        thought = None
        grabbed = None
        awake = False
        long = "--sleep" in sys.argv

        def event(k, x, y):
            now = clock()
            ui.handle(k, x, y, now)
            return now

        def lift():
            nonlocal grabbed
            x, y = p.actor
            event("press", x, y - 92)
            event("move", 1270, 490)
            grabbed = clock()
            ui.root.after(250, wind)

        def wind():
            event("move", 1470, 460)
            ui.root.after(64, throw)

        def throw():
            times["drop"] = event("release", 1715, 431)
            assert p.airborne and p.flight.vx > 900
            flights.append(p.flight)

        def record(k, now):
            times[k] = now
            print(round(now - start, 3), k, ui.layer.bounds, flush=True)

        def check():
            nonlocal previous, thought, awake
            now = clock()
            assert now - start < 98 and not ui.error
            view = p.visual_at()
            if view.key != previous:
                record(view.key, now)
                seen.append(view.key)
                previous = view.key
            if p.key == "situp":
                if thought is None:
                    thought = p.daze.phrase
                assert thought and thought == p.daze.phrase
                if p.frame.index >= SEATED and "sitting" not in times:
                    record("sitting", now)
                if p.frame.index >= RECOVER and "rise" not in times:
                    record("rise", now)
            if p.key == "idle" and "rise" in times and "recovered" not in times:
                record("recovered", now)
                expected = range(SWAY_START, SWAY_END + 1)
                gaps = [i for i in expected if i not in presented]
                points = list(presented.values())
                delays = [1000 * (b - a) for a, b in zip(points, points[1:])]
                assert len(delays) > 0
                print(
                    "BALANCE",
                    len(points),
                    "/",
                    len(expected),
                    "max gap ms",
                    round(max(delays), 2),
                    "skips",
                    gaps,
                    flush=True,
                )
                assert list(presented) == sorted(presented)
                motion = flights[0]
                spin = (
                    "situpL"
                    if (motion.impact_vx if abs(motion.impact_vx) > 30 else motion.heading) < 0
                    else "situp"
                )
                assert seen[:6] == ["wave", "panic", "stunned", "seatin", spin, "idle"], seen
                assert abs(times[spin] - times["seatin"] - TOUCH_FRAMES / SIT_FPS) < 0.10
                assert abs(times["sitting"] - times["seatin"] - SEATED / SIT_FPS) < 0.10
                assert abs(times["recovered"] - times["seatin"] - SIT_LENGTH / SIT_FPS) < 0.10
                assert times["drop"] <= times["stunned"] < times["seatin"]
                assert len(flights) == 1
                print(
                    preset,
                    "contacts",
                    motion.total,
                    "floor rebounds",
                    motion.response.returns,
                    "flight",
                    round(motion.time, 3),
                    flush=True,
                )
                assert motion.touchdown and motion.total >= 5 and motion.response.returns >= 3
                assert abs(times["seatin"] - times["drop"] - motion.time) < 0.12
                duration = times["rise"] - times["sitting"]
                print("One second seated", round(duration, 3), thought, flush=True)
                assert abs(duration - 1) < 0.09
                assert p.daze is None and p.y == p.layout.floor
                if not long:
                    ui.quit()
                    return
            if long and p.in_bed:
                assert 60 <= times["sleep"] - times["drop"] < 60.4
                if p.asleep and "pillow" not in times:
                    record("pillow", now)
                if view.key == "turn" and not awake and view.index > 32:
                    assert p.asleep
                    x, y = p.actor
                    event("press", x, y - 42)
                    event("release", x, y - 42)
                    assert p.key == "wake"
                    awake = True
            if awake and p.key == "idle":
                assert {"turn", "turnrise", "wake"} <= set(seen) and p.bag.todo == []
                ui.quit()
                return
            ui.root.after(6, check)

        ui.root.after(220, lift)
        ui.root.after(85, check)
        ui.run()
        assert grabbed and ui.layer.closed and ui.layer.count > 60
        assert json.loads(cfg.read_text("utf8"))["sleep_minutes"] == 1
        assert json.loads(cfg.read_text("utf8"))["rebound"] == preset
        print("PASS", ui.layer.count, "composited images", round(clock() - start, 3), "seconds")


if __name__ == "__main__":
    test()
