"""Run with python tests/test_physics.py. No windows, artwork or Tk required."""

import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from physics import Motion, ThrowSampler
from rebound import DEFAULT_REBOUND, PROFILES


class SamplingTests(unittest.TestCase):
    def test_uneven_samples_and_absolute_coords(self):
        s = ThrowSampler()
        for dt in (0, 0.016, 0.024, 0.073, 0.101):
            s.add(-2000 + 800 * dt, -32 - 650 * dt, 345676.0 + dt)
        vx, vy = s.velocity(345676.101, 224)
        self.assertAlmostEqual(vx, 800, places=5)
        self.assertAlmostEqual(vy, -650, places=5)

    def test_no_fling_when_stationary_slow_or_paused(self):
        s = ThrowSampler()
        self.assertEqual(s.velocity(0, 224), (0, 0))
        s.add(10, 11, 0)
        s.add(10, 11, 0.05)
        s.add(13, 12, 0.1)
        self.assertEqual(s.velocity(0.1, 224), (0, 0))
        s.add(220, 12, 0.13)
        self.assertGreater(s.velocity(0.13, 224)[0], 0)
        s.add(220, 12, 0.22)
        self.assertEqual(s.velocity(0.22, 224), (0, 0))
        s.add(300, 12, 1.0)
        self.assertEqual(s.velocity(1.0, 224), (0, 0))

    def test_sparse_invalid_and_duplicate_samples(self):
        s = ThrowSampler()
        s.add(-40, 0, 0)
        s.add(0, 0, 0.1)
        s.add(40, 0, 0.1)
        s.add(200, 0, 0.09)
        s.add(0, math.nan, 0.102)
        self.assertAlmostEqual(s.velocity(0.1, 224)[0], 800)
        self.assertEqual(s.velocity(0.3, 224), (0, 0))
        s.add(20, 0, 1.0)
        s.add(1000, 0, 1.0001)
        self.assertEqual(s.velocity(1.0001, 224), (0, 0))
        s.add(2100, 0, 1.025)
        for key, profile in PROFILES.items():
            self.assertAlmostEqual(
                math.hypot(*s.velocity(1.025, 224, key)), 224 * profile.max_speed
            )
        self.assertEqual(s.velocity(1.025, 224), s.velocity(1.025, 224, DEFAULT_REBOUND))


class MotionTests(unittest.TestCase):
    bounds = (-1600, -240, -300, 630)

    def test_stationary_release_falls(self):
        p = Motion(-490, -89, 0, 0, 150)
        self.assertFalse(p.resting)
        self.assertEqual(p.step(9, self.bounds), {"bottom"})
        self.assertEqual((p.x, p.y), (-490, 630))
        self.assertTrue(p.resting)

    def test_each_edge_and_direction(self):
        cases = [
            ("left", -1598, 100, -1000, 0, "vx", 1),
            ("right", -302, 100, 1000, 0, "vx", -1),
            ("top", -1000, -238, 0, -1000, "vy", 1),
            ("bottom", -1000, 628, 0, 1000, "vy", -1),
        ]
        for edge, x, y, vx, vy, axis, sign in cases:
            p = Motion(x, y, vx, vy, 224)
            self.assertEqual(p.step(0.01, self.bounds), {edge})
            self.assertGreater(sign * getattr(p, axis), 0)
            self.assertLess(abs(getattr(p, axis)), 1000)

    def test_upward_ballistics_and_decaying_bounces(self):
        p = Motion(-1200, 520, 100, -800, 224)
        p.step(0.1, self.bounds)
        self.assertLess(p.y, 520)
        self.assertLess(p.vy, 0)
        speeds = []
        for _ in range(900):
            if "bottom" in p.step(0.005, self.bounds):
                speeds.append(abs(p.vy))
            if p.resting:
                break
        self.assertGreaterEqual(len(speeds), 2)
        self.assertLessEqual(len(speeds), 5)
        self.assertTrue(all(a > b for a, b in zip(speeds, speeds[1:])))
        self.assertTrue(p.resting)
        self.assertEqual((p.y, p.vx, p.vy), (630, 0, 0))
        self.assertEqual(p.step(3, self.bounds), set())

    def test_partition_invariance_and_missed_frames(self):
        for size in (130, 224, 460):
            for state in [
                (-1200, 500, -1700, -2540),
                (-310, 630, 2200, 0),
                (-1510, -80, 1000, 500),
                (-300, -240, 1400, -800),
            ]:
                result = []
                for fps in (1, 15, 24, 60, 137):
                    p = Motion(*state, size)
                    hits = set()
                    for _ in range(9 * fps):
                        hits.update(p.step(1 / fps, self.bounds))
                        self.assertTrue(-1600 <= p.x <= -300)
                        self.assertTrue(-240 <= p.y <= 630)
                    self.assertTrue(p.resting)
                    result.append((p.x, hits))
                for x, hits in result[1:]:
                    self.assertAlmostEqual(x, result[0][0], places=6)
                    self.assertEqual(hits, result[0][1])

    def test_random_workareas_and_long_pauses(self):
        rng = random.Random(1209)
        for _ in range(500):
            l, t = rng.randint(-4000, 0), rng.randint(-2000, 0)
            r, b = l + rng.randint(1, 3900), t + rng.randint(1, 2100)
            p = Motion(
                rng.uniform(l, r),
                rng.uniform(t, b),
                rng.uniform(-5000, 5000),
                rng.uniform(-5000, 5000),
                rng.randint(100, 500),
            )
            for _ in range(100):
                p.step(rng.uniform(0.003, 0.4), (l, t, r, b))
                self.assertTrue(l <= p.x <= r and t <= p.y <= b)
                if p.resting:
                    break
            self.assertTrue(p.resting)
            self.assertEqual((p.y, p.vx, p.vy), (b, 0, 0))

    def test_tiny_workarea_and_corner(self):
        p = Motion(0, 0, -350, -800, 224)
        self.assertEqual(p.step(0.01, (0, 0, 100, 110)), {"left", "top"})
        p.step(90, (-89, 11, -89, 11))
        self.assertTrue(p.resting)
        self.assertEqual((p.x, p.y), (-89, 11))
        p = Motion(-1200, 100, 6000, -5000, 224)
        self.assertEqual(p.step(100, self.bounds), {"left", "right", "top", "bottom"})
        self.assertTrue(p.resting)


if __name__ == "__main__":
    unittest.main(verbosity=2)
