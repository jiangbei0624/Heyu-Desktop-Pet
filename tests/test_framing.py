"""Regression checks for desk edges, recovery poses and dialogue bubbles."""

import os
import sys
import unittest
from pathlib import Path
from random import Random

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "src"))
from engine import Player, screen_rect
from library import Library
from settings import Layout


class Framing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if os.getenv("HEYU_DRAFT"):
            from pilot import subset

            cls.lib = subset()
        else:
            cls.lib = Library(base / "src" / "assets")

    def player(self):
        return Player(self.lib, Layout((0, 0, 1920, 1032), 1, 100, self.lib), 0, Random(22))

    def test_departing_paper_crane_never_squeezes_the_actor(self):
        from renderer import Frames

        if "crane" not in self.lib:
            self.skipTest("Draft without paper crane")

        class Surface:
            def show(self, pixels, w, h, x, y):
                self.result = pixels, w, h, x, y

        p = self.player()
        p.x = p.layout.idle[2]
        p.play("crane", 0)
        p.advance(105 / 24, False)
        frames = Frames(self.lib)
        surface = Surface()
        try:
            frames.show(p, surface)
            data, w, h, x, y = surface.result
            original_width = round(p.cell.w * p.layout.scale)
            self.assertLess(w, original_width)
            self.assertLessEqual(x + w, 1920)
            self.assertLess(abs(p.offset[0]), 8)
            self.assertEqual(len(data), 4 * w * h)
            full = frames.get((p.frame, original_width, h))
            for r in range(h):
                start = r * original_width * 4
                self.assertEqual(data[r * w * 4 : (r + 1) * w * 4], full[start : start + w * 4])
        finally:
            frames.close()

    def test_no_drift_in_middle(self):
        for k in self.lib.pool:
            if self.lib[k].kind != "pose":
                continue
            p = self.player()
            p.x = 960
            p.play(k, 0)
            for _ in range(3):
                if p.key == "idle":
                    break
                clip = p.current
                for i in range(len(clip.cells)):
                    p.advance(p.start + i / clip.fps, False)
                    self.assertAlmostEqual(p.offset[0], 0, msg=k)
                p.advance(p.start + clip.duration, False)
                if p.asleep:
                    p.tap(p.start + clip.duration)
            self.assertEqual(p.key, "idle")
            self.assertEqual(p.x, 960)

    def test_no_edge_jump(self):
        for k in self.lib.pool:
            if self.lib[k].kind != "pose":
                continue
            for edge in (0, 2):
                p = self.player()
                p.x = p.layout.idle[edge]
                initial = p.x
                p.play(k, 0)
                shifts = [0.0]
                for _ in range(3):
                    if p.key == "idle":
                        break
                    clip = p.current
                    for i in range(len(clip.cells)):
                        p.advance(p.start + i / clip.fps, False)
                        x, y, w, h = screen_rect(p)
                        shifts.append(x - p.x - p.cell.left * p.layout.scale)
                        self.assertTrue(x >= 0 and x + w <= 1920 and y >= 0 and y + h <= 1032)
                    p.advance(p.start + clip.duration, False)
                    if p.asleep:
                        p.tap(p.start + clip.duration)
                self.assertEqual(p.key, "idle")
                shifts.append(0.0)
                self.assertAlmostEqual(p.x, initial)
                jump = max(abs(a - b) for a, b in zip(shifts, shifts[1:]))
                self.assertLess(jump, 0.09 * p.layout.height, (k, edge, jump))

    def test_pause_keeps_first_visible_frame(self):
        p = self.player()
        p.play("sneakL", 1)
        p.advance(2.25)
        saved = p.frame, p.x, p.y
        p.pause_for(35)
        p.advance(37.25)
        self.assertEqual(saved, (p.frame, p.x, p.y))
        p.drag(420, 400, 38)
        p.drop(-800, -100, 38, True)
        p.advance(38.18)
        saved = p.x, p.y
        p.pause_for(15)
        p.advance(53.18)
        self.assertAlmostEqual(saved[0], p.x)
        self.assertAlmostEqual(saved[1], p.y)

    def test_recovery(self):
        for k, target in (("sleep", "wake"), ("heart", "heart_out"), ("tea", "tea_out")):
            if k not in self.lib:
                continue
            p = self.player()
            p.play(k, 5)
            p.advance(5 + p.current.duration + 0.002, False)
            if k == "sleep":
                self.assertTrue(p.asleep)
                p.tap(p.start + p.current.duration + 0.05)
            self.assertEqual(p.key, target)
            self.assertNotIn(target, self.lib.pool)
            p.advance(p.start + p.current.duration + 0.002, False)
            self.assertEqual(p.key, "idle")


if __name__ == "__main__":
    unittest.main(verbosity=2)
