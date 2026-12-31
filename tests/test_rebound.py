"""Regression examples and invariants for the three V3.1.3 rebound curves."""

import json
import math
import sys
import tempfile
import unittest
from pathlib import Path
from random import Random

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))
from engine import Player, screen_rect
from library import Library
from physics import Motion
from rebound import DEFAULT_REBOUND, PROFILES
from settings import Layout, Settings


class Rebound(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Library(BASE / "src" / "assets")
        cls.layout = Layout((0, 0, 1920, 1032), 1, 90, cls.lib)

    def throw(self, preset="chain", params=(1580, 492, 1620, -640), dt=1 / 120):
        p = Player(self.lib, self.layout, 0, Random(8))
        p.rebound = preset
        x, y, vx, vy = params
        p.drag(x, y, 0.4)
        p.drop(vx, vy, 1, True)
        b = p.flight
        episode = None
        events = []
        for i in range(1, 5000):
            now = 1 + i * dt
            p.advance(now, False, tricks=False, sleep_minutes=0)
            events.extend(b.contacts)
            self.assertEqual(p.events, tuple(h.edge for h in b.contacts))
            if b.impacts.dizzy:
                self.assertIsNotNone(p.daze)
                if episode is None:
                    episode = p.daze
                self.assertIs(p.daze, episode)
                if p.airborne:
                    self.assertFalse(episode.phrase)
                    self.assertEqual(p.visual_at().key, "stunned")
            if not p.airborne:
                break
            self.assertEqual(p.key, "carry")
        self.assertFalse(p.airborne)
        self.assertEqual(len(events), b.total)
        self.assertEqual(p.key, "situp")
        self.assertEqual(p.visual_at().key, "seatin")
        self.assertTrue(b.touchdown)
        self.assertEqual(p.y, self.layout.floor)
        self.assertIn(p.daze.phrase, self.lib.thoughts)
        self.assertEqual(len(p.thoughts.todo), len(self.lib.thoughts) - 1)
        self.assertEqual(p.bag.todo, [])
        p.advance(now + p.current.duration + 0.02, False, tricks=False, sleep_minutes=0)
        self.assertEqual(p.key, "idle")
        self.assertIsNone(p.daze)
        return b, events

    def test_identical_gesture_in_three_modes(self):
        results = {key: self.throw(key) for key in PROFILES}
        self.assertEqual(DEFAULT_REBOUND, "chain")
        self.assertEqual([b.total for b, h in results.values()], [2, 8, 12])
        self.assertEqual([b.response.returns for b, h in results.values()], [0, 4, 6])
        self.assertEqual(
            [h.edge for h in results["chain"][1]],
            ["right", "bottom", "left", "bottom", "right", "bottom", "bottom", "bottom"],
        )
        for name, (b, events) in results.items():
            self.assertEqual(events[0].incoming, 1620)
            self.assertAlmostEqual(events[0].outgoing / events[0].incoming, PROFILES[name].wall)
            self.assertLess(b.time, 7)
            self.assertTrue(all(h.outgoing < h.incoming for h in events))
            lift = [h.outgoing for h in events if h.edge == "bottom"]
            self.assertEqual(lift[-1], 0)
            self.assertTrue(all(a > b for a, b in zip(lift, lift[1:])))

    def test_throw_across_the_floor_starts_an_arc_without_extra_energy(self):
        y = self.layout.motion[-1]
        for vx in (-1950, 1950):
            b = Motion(860, y, vx, 0, self.layout.height)
            b.step(0.01, self.layout.motion, seat=True)
            self.assertLess(b.y, y)
            self.assertLess(b.vy, 0)
            self.assertAlmostEqual(b.vx**2 + b.vy**2 + 2 * b._g * (y - b.y), vx**2, places=6)
            b, events = self.throw(params=(860, y, vx, 0))
            self.assertGreaterEqual(b.total, 5)
            self.assertTrue({"left", "right", "bottom"} <= {c.edge for c in events})

    def test_slow_placement_keeps_the_same_small_bounces(self):
        seq = []
        for preset in PROFILES:
            b = Motion(820, 885, 0, 0, self.layout.height, preset)
            b.step(12, self.layout.motion, seat=True)
            self.assertFalse(b.touchdown)
            self.assertFalse(b.impacts.dizzy)
            self.assertTrue(b.resting)
            self.assertEqual(b.total, 3)
            seq.append([h.outgoing for h in b.contacts])
        self.assertEqual(seq[0], seq[1])
        self.assertEqual(seq[0], seq[2])

    def test_long_tick_preserves_every_repeated_contact_and_direction(self):
        for key in PROFILES:
            summaries = []
            for dt in (1 / 240, 1 / 72, 1 / 30, 0.39, 1.25, 99):
                b = Motion(196, 256, -2390, -1780, 186, key)
                events = []
                for _ in range(4000):
                    b.step(dt, (72, 182, 872, 865), seat=True)
                    events.extend(
                        (h.edge, round(h.time, 6), round(h.incoming, 5), round(h.outgoing, 5))
                        for h in b.contacts
                    )
                    if b.resting:
                        break
                self.assertTrue(b.resting and b.touchdown)
                self.assertEqual(b.total, len(events))
                self.assertTrue(all(a[1] <= c[1] for a, c in zip(events, events[1:])))
                summaries.append((events, round(b.x, 5)))
                if key != "soft":
                    self.assertGreater(sum(c[0] == "bottom" for c in events), 4)
            for item in summaries[1:]:
                self.assertEqual(item, summaries[0])

    def test_contact_pose_touches_boundary_without_moving_root(self):
        p = Player(self.lib, self.layout, 0, Random(71))
        p.drag(1600, 480, 0.4)
        p.drop(2370, -1420, 1, True)
        checked = set()
        t = 1
        while p.airborne and t < 15:
            t += p.next_ms(t) / 1000
            p.advance(t, False)
            if not p.airborne or not p.events:
                continue
            old = p.x, p.y
            x, y, w, h = screen_rect(p)
            self.assertEqual(old, (p.x, p.y))
            distances = {"left": x, "right": 1920 - x - w, "top": y, "bottom": 1032 - y - h}
            for edge in p.events:
                checked.add(edge)
                self.assertLessEqual(abs(distances[edge]), 4, (edge, distances))
        self.assertEqual(checked, {"top", "right", "bottom", "left"})

    def test_interrupted_throw_resets_without_a_stray_bubble(self):
        p = Player(self.lib, self.layout, 0, Random(1))
        p.drag(1580, 492, 0.2)
        p.drop(1620, -640, 1, True)
        p.advance(2.2, False)
        self.assertTrue(p.airborne)
        self.assertIsNotNone(p.daze)
        p.play("bow", 2.21)
        p.drag(750, 915, 2.22)
        self.assertIsNone(p.daze)
        p.drop(0, 0, 2.45, True)
        for j in range(400):
            p.advance(2.45 + j / 100, False)
            self.assertNotIn(p.key, ("situp", "bow"))
        self.assertEqual(p.key, "idle")
        self.assertEqual(p.thoughts.todo, [])

    def test_settings_upgrade_and_snapshot_per_throw(self):
        with tempfile.TemporaryDirectory() as where:
            file = Path(where) / "state.json"
            for malformed in (None, {}, "retired", 2, True):
                file.write_text(
                    json.dumps(dict(rebound=malformed, roam=False, sleep_minutes=1, zoom=90)),
                    encoding="utf8",
                )
                cfg = Settings(file)
                self.assertEqual(cfg.rebound, "chain")
                self.assertEqual(cfg.sleep_minutes, 1)
                self.assertFalse(cfg.options["roam"])
            for name in PROFILES:
                cfg.rebound = name
                cfg.save(1812, 1029)
                self.assertEqual(Settings(file).rebound, name)
                self.assertEqual(Settings(file).zoom, 90)
        p = Player(self.lib, self.layout, 0, Random(81))
        p.drag(1580, 492, 0.4)
        p.drop(1620, -640, 1, True)
        p.rebound = "soft"
        self.assertEqual(p.flight.response.profile, PROFILES["chain"])
        p.drag(1515, 842, 1.2)
        p.drop(100, 300, 1.22, True)
        self.assertEqual(p.flight.response.profile, PROFILES["soft"])

    def test_randomized_energy_dissipation(self):
        rng = Random(313)
        for k in range(210):
            key = tuple(PROFILES)[k % 3]
            height = rng.randrange(108, 470)
            bounds = (-840, -225, rng.randrange(-820, 2010), rng.randrange(-130, 1100))
            l, t, r, ground = bounds
            b = Motion(
                rng.uniform(l, r),
                rng.uniform(t, ground),
                rng.uniform(-3500, 3500),
                rng.uniform(-2950, 2950),
                height,
                key,
            )

            def energy():
                return (b.vx**2 + b.vy**2) / 2 + b._g * (ground - b.y)

            for j in range(460):
                old = energy()
                b.step(rng.uniform(0.003, 0.14), bounds, seat=True)
                self.assertTrue(math.isfinite(energy()))
                self.assertLessEqual(energy(), old + 0.00001)
                self.assertTrue(l <= b.x <= r and t <= b.y <= ground)
                if b.resting:
                    break
            self.assertTrue(b.resting)
            self.assertEqual(energy(), 0)


if __name__ == "__main__":
    unittest.main()
