"""Isolated UI and animation checks on real, already-rendered clips."""

import json
import sys
import tempfile
import time
from pathlib import Path

from PIL import ImageGrab

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))

from desktop_pet import ROOT, DesktopPet, clock
from engine import screen_rect
from library import Library

qa = BASE / "qa"
qa.mkdir(exist_ok=True)


def subset():
    from library import load

    f = ROOT / "assets"
    data = json.loads((f / "catalog.json").read_text("utf8"))
    lib = Library.__new__(Library)
    dict.__init__(lib)
    for spec in data["actions"]:
        if (f / (spec["key"] + ".hya")).exists() and (
            not spec.get("after") or (f / (spec["after"] + ".hya")).exists()
        ):
            lib[spec["key"]] = load(f, spec)
    for key in data["support"]:
        if (f / (key + ".hya")).exists():
            lib[key] = load(f, {"key": key}, False)
    lib.variants = {}
    lib.alias = {}
    lib.height = 480
    lib.pool = tuple(k for k, v in lib.items() if v.exposed)
    lib.steps = ("sneakL", "sneakR")
    lib.extents = {
        k: (
            min(i.left for i in c.cells),
            min(i.top for i in c.cells),
            max(i.right for i in c.cells),
            max(i.bottom for i in c.cells),
        )
        for k, c in lib.items()
    }
    return lib


def run():
    with tempfile.TemporaryDirectory() as t:
        sample = Path(t) / "state.json"
        ui = DesktopPet(subset() if "draft" in sys.argv else None, sample, True)
        root = ui.root
        p = ui.player

        def check():
            try:
                assert ui.tray
                assert p.key == "wave", p.key
                assert not ui.error, ui.error
                print(
                    "Layer",
                    ui.layer.handle,
                    "Tray",
                    ui.tray.hwnd,
                    "First",
                    p.frame,
                    screen_rect(p),
                    flush=True,
                )
                ui.panel.open(1450, 950, p.layout.area, p.layout.dpi)
                root.after(180, snap)
            except Exception:
                ui.quit()
                raise

        def snap():
            try:
                panel = ui.panel
                assert panel.win
                hwnd = int(panel.win.frame(), 0)
                cap = ImageGrab.grab(window=hwnd)
                cap.save(qa / "panel.png")
                print("Menu", panel.win.geometry(), cap.size, flush=True)
                assert cap.width > 320
                assert ui.cfg.rebound == p.rebound == "chain"
                for level in ("soft", "spring", "chain"):
                    panel.choose(("rebound", level))
                    assert ui.cfg.rebound == p.rebound == level
                panel.choose("sound")
                assert not ui.cfg.options["sound"]
                panel.choose("roam")
                assert not ui.cfg.options["roam"]
                panel.choose("tricks")
                assert not ui.cfg.options["tricks"]
                panel.choose("tricks")
                assert ui.cfg.options["tricks"]
                for v in (1, 3, 10, 15, 30, 0, 5):
                    panel.choose(("delay", v))
                    assert ui.cfg.sleep_minutes == v
                panel.choose("plus")
                assert ui.cfg.zoom == 115
                panel.choose("minus")
                assert ui.cfg.zoom == 100
                panel.choose(("clip", "sneakL"))
                assert not panel.win
                assert p.key == "sneakL"
                ui.toggle_visible()
                assert ui.hidden
                ui.toggle_visible()
                ui.draw()
                begin = clock()
                x, y = p.x, p.y
                ui.handle("press", x, y - 75, begin)
                ui.handle("move", x - 75, y - 255, begin + 0.05)
                assert p.dragging
                assert p.visual_at().key == "panic"
                ui.handle("release", x - 130, y - 295, begin + 0.08)
                assert p.airborne
                impacts = []
                reactions = set()
                for j in range(1, 1651):
                    p.advance(begin + 0.08 + j / 100, False)
                    impacts.extend(p.events)
                    if p.visual_at().key not in reactions:
                        ui.draw()
                        reactions.add(p.visual_at().key)
                assert impacts.count("bottom") >= 3 and p.y == p.layout.floor, (impacts, p.y)
                assert p.key == "idle"
                print("Drop", impacts, p.x, p.y, reactions, flush=True)
                assert {"idle", "panic", "stunned", "seatin"} <= reactions, reactions
                assert len(reactions & {"situp", "situpL"}) == 1, reactions
                assert "land" not in reactions
                tapped = []
                real_play = ui.sound.play
                ui.sound.play = lambda: tapped.append(1)
                ui.handle("press", p.x, p.y - 32, clock())
                ui.handle("release", p.x, p.y - 32, clock())
                assert p.action in ui.lib.pool and not tapped, p.frame
                ui.toggle("sound")
                for j in range(len(ui.lib.pool) * 2):
                    ui.handle("press", p.x, p.y - 32, clock())
                    ui.handle("release", p.x, p.y - 32, clock())
                    assert p.action in ui.lib.pool or p.key == "wake"
                    if p.in_bed:
                        p.advance(p.start + p.current.duration, False)
                        ui.random_action()
                        assert p.key == "wake"
                        p.advance(p.start + p.current.duration, False)
                        assert p.key == "idle"
                        assert tapped.pop() == 1
                assert len(tapped) == 2 * len(ui.lib.pool)
                if p.in_bed:
                    p.advance(p.start + 10, False)
                    p.tap(p.start + 10)
                    p.advance(p.start + p.current.duration, False)
                p.play("sleep", clock())
                p.advance(p.start + 5.5 + p.dream.first / 24 + 3, False)
                assert p.visual_at().key == "turn"
                ui.draw()
                ui.panel.open(1450, 950, p.layout.area, p.layout.dpi)
                assert ui.panel.win and p.asleep
                ui.panel.choose("random")
                assert p.key == "wake" and p.visual_at().key == "turnrise"
                assert tapped.pop() == 1
                ui.draw()
                p.advance(p.start + p.current.duration, False)
                assert p.key == "idle"
                ui.sound.play = real_play
                if "sound" in sys.argv:
                    ui.handle("press", p.x, p.y - 32, clock())
                    ui.handle("release", p.x, p.y - 32, clock())
                    assert ui.sound._started
                    time.sleep(0.19)
                    print("Real Windows tap dispatch OK")
                ui.draw()
                ui.save()
                saved = json.loads(sample.read_text("utf8"))
                assert saved["sound"] and saved["sleep_minutes"] == 5 and saved["tricks"]
                print("Integrated clicks", len(tapped), "GDI test and persistence OK", flush=True)
            finally:
                ui.quit()

        root.after(310, check)
        ui.run()
        assert ui.closing and not ui.layer.handle
        print("UI PASS")


if __name__ == "__main__":
    run()
