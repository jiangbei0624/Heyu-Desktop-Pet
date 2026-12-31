"""Tests on the shipped, indexed V3.1 assets and controller. No global input."""

import os
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from random import Random
from unittest.mock import patch

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "src"))
from audio import ClickSound
from engine import Frame, Player, screen_rect
from gestures import Gestures
from library import Library
from renderer import Frames
from settings import Layout, Settings

NORMAL = (0, 0, 1920, 1032)
AREAS = (
    NORMAL,
    (-1920, -470, 0, 610),
    (35, 0, 1400, 720),
    (0, 40, 800, 640),
    (3840, -220, 4920, 1700),
)
PUBLIC = (
    "wave curious bow stomp stretch sneakL sneakR hop spin chase crane heart fan tea sleep".split()
)


class Controller(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.getenv("HEYU_DRAFT"):
            from pilot import subset

            cls.lib = subset()
        else:
            cls.lib = Library(base / "src" / "assets")

    def player(self, area=NORMAL, dpi=1, zoom=100, seed=31):
        return Player(self.lib, Layout(area, dpi, zoom, self.lib), 0, Random(seed))

    def test_catalog(self):
        self.assertEqual(list(self.lib.pool), PUBLIC)
        self.assertEqual(self.lib.steps, ("sneakL", "sneakR"))
        self.assertEqual(self.lib.variants, {"chase": "chaseL"})
        self.assertFalse(
            any(k.lower() in ("walk", "run", "dash", "trot", "pursuit") for k in self.lib)
        )
        for k in ("chase", "chaseL", "sneakL", "sneakR"):
            self.assertEqual(self.lib[k].fps, 48)
        for a, b in [("chase", "chaseL"), ("sneakR", "sneakL")]:
            self.assertGreater(self.lib[a].distance, 200)
            self.assertAlmostEqual(self.lib[a].distance, -self.lib[b].distance, places=2)
            for l, r in zip(self.lib[a].cells, self.lib[b].cells):
                self.assertAlmostEqual(l.travel, -r.travel, places=2)

    def test_bag(self):
        for seed in range(60):
            p = self.player(seed=seed)
            draws = []
            now = 0.0
            for _ in range(len(self.lib.pool) * 5):
                key = p.tap(now)
                draws.append(key)
                if key == "sleep":
                    now += p.current.duration
                    p.advance(now, False)
                    self.assertEqual(p.tap(now), "wake")
                    now += p.current.duration
                    p.advance(now, False)
                now += 0.25
            self.assertTrue(all(a != b for a, b in zip(draws, draws[1:])))
            n = len(self.lib.pool)
            for k in range(0, len(draws), n):
                self.assertCountEqual(draws[k : k + n], self.lib.pool)

    def test_automatic_is_only_full_steps(self):
        for area in AREAS:
            p = self.player(area)
            if not os.getenv("HEYU_DRAFT"):
                self.assertEqual(p.key, "idle")
            sides = set()
            for _ in range(160):
                ts = p.roam_due + 0.001
                p.advance(ts, False, tricks=False, sleep_minutes=0)
                self.assertEqual(p.key, "idle")
                start = p.x
                p.advance(ts, True, tricks=False, sleep_minutes=0)
                self.assertIn(p.key, ("sneakL", "sneakR"))
                sides.add(p.key)
                target = start + p.current.distance * p.layout.scale
                p.advance(ts + p.current.duration + 0.003, False, tricks=False, sleep_minutes=0)
                self.assertEqual(p.key, "idle")
                self.assertAlmostEqual(p.x, target)
            self.assertEqual(sides, {"sneakR", "sneakL"})

    def test_chase_runway_and_turn(self):
        for area in AREAS:
            for side in (-1, 1):
                p = self.player(area)
                p.x = p.layout.idle[0 if side == 1 else 2]
                p.play("chase", 2)
                self.assertEqual(p.action, "chase")
                self.assertEqual(p.key, "chase" if side == 1 else "chaseL")
                start = p.x
                seq = [(p.advance(2 + i / 48, False), p.x) for i in range(487)]
                self.assertGreater((p.x - start) * side, p.layout.height * 1.35)
                self.assertLess(abs(seq[71][1] - start), p.layout.height * 0.05)
                self.assertLess(abs(seq[-1][1] - seq[-58][1]), p.layout.height * 0.04)
                self.assertLess(
                    max(abs(b[1] - a[1]) for a, b in zip(seq, seq[1:])), p.layout.height * 0.066
                )
                last = p.x
                p.advance(2 + 487 / 48, False)
                self.assertEqual(p.key, "idle")
                self.assertAlmostEqual(p.x, last, places=2)

    def test_frames_stay_in_work_area(self):
        for area in AREAS:
            l, t, r, b = area
            for dpi, z in ((1, 60), (1, 100), (1.5, 130), (2, 200)):
                p = self.player(area, dpi, z)
                for x in [p.layout.idle[0], (l + r) / 2, p.layout.idle[2]]:
                    for key in self.lib.pool:
                        p.x, p.y = x, p.layout.floor
                        p.set_clip(key, 0)
                        for trial in range(2):
                            clip = p.current
                            for i in range(0, len(clip.cells), 7):
                                p.advance(i / clip.fps + p.start, False)
                                xx, yy, ww, hh = screen_rect(p)
                                self.assertTrue(
                                    l <= xx and xx + ww <= r and t <= yy and yy + hh <= b,
                                    (key, i, area, (xx, yy, ww, hh)),
                                )
                            p.advance(p.start + clip.duration, False)
                            if p.asleep:
                                p.tap(p.start + clip.duration)
                            if p.key == "idle":
                                break
                        self.assertEqual(p.key, "idle")

    def test_steps_match_foot_track(self):
        for key in self.lib.steps:
            p = self.player()
            p.x = x = 875
            p.play(key, 3)
            for i, cell in enumerate(p.current.cells):
                f = p.advance(3 + i / 48)
                self.assertEqual(f, Frame(key, i))
                self.assertAlmostEqual(p.x, x + p.layout.scale * cell.travel)
                self.assertAlmostEqual(p.y, p.layout.floor)
            self.assertAlmostEqual(abs(x - p.x), 118.125)

    def test_resize_does_not_restart(self):
        p = self.player()
        for k in ["sneakL", "sneakR", "chase"]:
            p.x = 925
            p.play(k, 1)
            p.advance(3.55, False)
            frame = p.frame
            before = p.x
            p.switch_layout(Layout(NORMAL, 1, 130, self.lib), 3.55)
            self.assertEqual(frame, p.advance(3.55, False))
            self.assertAlmostEqual(p.x, before)

    def test_flight_and_drag(self):
        p = self.player()
        p.drag(450, 420, 0)
        p.drop(0, 0, 0, True)
        p.advance(0.03)
        self.assertGreater(p.y, 420)
        p.play("wave", 0.03)
        self.assertTrue(p.airborne)
        hits = []
        for i in range(1, 1201):
            p.advance(0.03 + i / 120)
            hits.extend(p.events)
            if p.key == "wave":
                break
        self.assertGreaterEqual(hits.count("bottom"), 3)
        self.assertEqual(p.key, "wave")
        self.assertEqual(p.y, p.layout.floor)
        p.drag(510, 430, 8)
        p.drop(1250, -1100, 8, False)
        p.advance(11, False)
        self.assertEqual((p.x, p.y), (510, 430))
        self.assertFalse(p.airborne)

    def test_drag_and_click_separate(self):
        g = Gestures()
        g.press(510, 273, 10, 470, 460, 1)
        self.assertIsNone(g.move(512, 272, 10.02))
        self.assertEqual(g.release(10.03, 216), ("click", None))
        g.press(511, 273, 10.05, 470, 460, 1)
        g.move(520, 241, 10.06)
        self.assertEqual(g.move(538, 229, 10.08), (497, 416))
        event, v = g.release(10.08, 216)
        self.assertEqual(event, "drop")
        self.assertTrue(v[0] > 0 and v[1] < 0)
        self.assertIsNone(g.release(10.09, 216))

    def test_profile(self):
        with tempfile.TemporaryDirectory() as root:
            state = Path(root) / "private.json"
            s = Settings(state)
            self.assertEqual(s.options, dict(sound=True, bounce=True, roam=True, tricks=True))
            s.options["sound"] = False
            s.zoom = 115
            s.save(-138, 615)
            b = Settings(state)
            self.assertEqual((b.zoom, b.options["sound"], b.anchor), (115, False, (-138, 615)))
            state.write_text("not a json", "utf8")
            b = Settings(state)
            self.assertEqual(b.zoom, 100)

    def test_sound(self):
        import audio

        fn = base / "src" / "sounds" / "click.wav"
        with wave.open(str(fn)) as f:
            self.assertEqual((f.getnchannels(), f.getsampwidth()), (1, 2))
            n = f.getnframes()
            self.assertAlmostEqual(n / f.getframerate(), 0.14, places=3)
            peak = max(map(abs, struct.unpack("<%dh" % n, f.readframes(n))))
            self.assertTrue(1000 < peak < 30000)
        with patch.object(audio.winsound, "PlaySound") as play:
            s = ClickSound(fn)
            s.play()
            self.assertTrue(s._started)
            self.assertEqual(play.call_count, 1)
            self.assertEqual(play.call_args.args[0], str(fn))
            self.assertTrue(play.call_args.args[1] & audio.winsound.SND_ASYNC)
            s.close()
            s.play()
            self.assertFalse(s._started)
            self.assertTrue(s._closed)
            self.assertEqual(play.call_count, 2)

    def test_animated_window_has_alpha(self):
        f = Frames(self.lib, limit=2 * 1024**2)
        try:
            for key, clip in self.lib.items():
                p = self.player()
                p.frame = Frame(key, clip.preview)
                _, _, w, h = screen_rect(p)
                pix = f.get((p.frame, w, h))
                self.assertEqual(len(pix), w * h * 4)
                self.assertLessEqual(f.memory, f.limit)
                self.assertEqual(min(pix[3::4]), 0)
                self.assertEqual(max(pix[3::4]), 255)
                self.assertTrue(any(0 < a < 255 for a in pix[3::4]))
        finally:
            f.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
