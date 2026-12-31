"""Exercise the same 3.1.10 motion data and player as the packaged app, without mouse injection."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from random import Random

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "src"))
from dreams import PERIOD, RISE_LENGTH, Dream, wake_route
from engine import Frame, Player, screen_rect
from library import Library
from physics import Motion
from reactions import SETTLE, SETTLE_LENGTH, panic_index
from settings import DEFAULT_SLEEP, SLEEP_MINUTES, Layout, Settings

NORMAL = (0, 0, 1920, 1032)


class Behaviour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Library(base / "src" / "assets")

    def player(self, seed=1, area=NORMAL, zoom=100):
        return Player(self.lib, Layout(area, 1, zoom, self.lib), 0, Random(seed))

    def tick(self, p, t):
        return p.advance(t, False, tricks=False)

    def test_default_inactivity_with_autonomous_playback(self):
        self.assertEqual(DEFAULT_SLEEP, 5)
        for seed in range(18):
            p = self.player(seed)
            p.set_clip("wave", 0)
            choices = []
            for j in range(3001):
                t = j / 10
                before = p.key
                p.advance(t)
                if p.key != before and p.current.exposed:
                    choices.append(p.key)
                if j < 3000:
                    self.assertFalse(p.in_bed, (seed, j, choices))
                self.assertEqual(p.routine.last_touch, 0)
            self.assertTrue(p.in_bed, (seed, choices))
            self.assertEqual(p.key, "sleep")
            self.assertFalse(p.asleep)
            self.assertNotIn("chase", choices)
            self.assertNotIn("chaseL", choices)
            self.assertTrue(set(choices).intersection(self.lib.steps))
            poses = [k for k in choices if k in p.routine.poses.pool]
            self.assertGreaterEqual(len(poses), 3)
            self.assertEqual(len(poses), len(set(poses)))
            self.assertEqual(p.bag.todo, [])
            self.assertEqual(len(p.routine.poses.pool), 11)

    def test_auto_switches_independent_and_delay_disabled(self):
        p = self.player()
        p.advance(99999, False, tricks=False, sleep_minutes=0)
        self.assertEqual(p.key, "idle")
        p.advance(100000, False, tricks=True, sleep_minutes=0)
        self.assertIn(p.key, p.routine.poses.pool)
        q = self.player()
        q.advance(99999, True, tricks=False, sleep_minutes=0)
        self.assertIn(q.key, self.lib.steps)
        for delay in SLEEP_MINUTES[:-1]:
            p = self.player()
            p.advance(60 * delay - 0.01, False, tricks=False, sleep_minutes=delay)
            self.assertEqual(p.key, "idle")
            p.advance(60 * delay, False, tricks=False, sleep_minutes=delay)
            self.assertEqual(p.key, "sleep")

    def test_user_activity_and_hidden_time(self):
        p = self.player()
        p.play("wave", 299)
        self.tick(p, 303)
        self.tick(p, 598.9)
        self.assertEqual(p.key, "idle")
        p.drag(660, 500, 598.9)
        self.tick(p, 639)
        self.assertEqual(p.visual_at().key, "panic")
        p.drop(0, 0, 640, False)
        self.tick(p, 641)
        p.pause_for(61)
        self.tick(p, 1000.99)
        self.assertEqual(p.key, "idle")
        self.tick(p, 1001)
        self.assertEqual(p.key, "sleep")

    def test_read_old_options_and_save_new_options(self):
        with tempfile.TemporaryDirectory() as td:
            file = Path(td) / "pet_state_v31.json"
            file.write_text(
                json.dumps(dict(zoom=90, cx=1743, foot=1029, roam=False, bounce=True, sound=True))
            )
            cfg = Settings(file)
            self.assertEqual((cfg.zoom, cfg.anchor, cfg.options["roam"]), (90, (1743, 1029), False))
            self.assertTrue(cfg.options["tricks"])
            self.assertEqual(cfg.sleep_minutes, 5)
            cfg.options["tricks"] = False
            for delay in SLEEP_MINUTES:
                cfg.sleep_minutes = delay
                cfg.save(1773, 992)
                again = Settings(file)
                self.assertEqual(again.sleep_minutes, delay)
                self.assertEqual(again.options, cfg.options)
            for bogus in (-4, True, 5.0, "1", 59):
                file.write_text(json.dumps(dict(sleep_minutes=bogus)))
                self.assertEqual(Settings(file).sleep_minutes, 5)

    def test_roll_schedule_for_a_long_night(self):
        d = Dream(Random(2))
        self.assertIn(d.first, (216, 324))
        self.assertIsNone(d.turn_at(d.first - 1))
        total = 0
        for start, end in zip(d.starts, d.ends):
            a = start + d.first
            b = end + d.first
            self.assertIsNone(d.turn_at(a - 1))
            self.assertEqual(d.turn_at(a), 0)
            self.assertEqual(d.turn_at(b - 1), 215)
            self.assertIsNone(d.turn_at(b))
            self.assertEqual(d.turn_at(b - 54), 162)
            self.assertEqual(d.turn_at(a + 54), 54)
            self.assertEqual(d.turn_at(a + 54 + 10000 * d.cycle), 54)
            total += 1
        self.assertEqual(total, 32)
        p = self.player()
        p.play("sleep", 0)
        for ts in (5.5, 10, 70, 300, 3600, 7200, 86400, 9999999):
            p.advance(ts)
            self.assertTrue(p.asleep)
            self.assertGreaterEqual(p.frame.index, 132)
            self.assertIn(p.visual_at().key, ("sleep", "turn"))
            self.assertEqual(p.routine.last_touch, 0)

    def test_all_108_breath_phases_can_wake(self):
        starts = set()
        for i in range(PERIOD):
            p = self.player()
            p.play("sleep", 0)
            t = 5.5 + i / 24
            p.advance(t)
            self.assertEqual(p.visual_at(), Frame("sleep", 132 + i))
            self.assertEqual(p.tap(t), "wake")
            self.assertEqual(p.visual_at().key, "stir")
            starts.add(p.visual_at().index)
            self.assertEqual(p.visual_at(6), Frame("wake", 6))
            p.advance(t + p.current.duration)
            self.assertEqual(p.key, "idle")
        self.assertEqual(len(starts), 36)

    def test_all_216_turn_phases_can_wake(self):
        self.assertEqual(len(self.lib["turnrise"].cells), RISE_LENGTH)
        samples = set()
        for i in range(216):
            p = self.player(i)
            p.play("sleep", 0)
            d = p.dream
            phase = i if i < 162 else d.ends[0] - 216 + i
            t = 5.5 + (d.first + phase) / 24
            p.advance(t)
            self.assertEqual(p.visual_at(), Frame("turn", i))
            self.assertEqual(p.tap(t), "wake")
            path = wake_route(i)
            samples.add(path[0])
            self.assertEqual(p.visual_at(), Frame("turnrise", path[0]))
            self.assertEqual(p.current.duration, (len(path) + 81) / 24)
            self.assertEqual(p.tap(t + 0.001), "wake")
            self.assertEqual(p.start, t)
            self.assertEqual(p.bag.todo, [])
            for j, index in enumerate(path):
                p.advance(t + j / 24)
                self.assertEqual(p.visual_at(), Frame("turnrise", index))
                self.assertIs(p.cell, self.lib["turnrise"].cells[index])
                screen_rect(p)
            p.advance(t + len(path) / 24)
            self.assertEqual(p.visual_at(), Frame("wake", 0))
            p.advance(t + p.current.duration)
            self.assertEqual(p.key, "idle")
            self.assertIsNone(p.wake_clip)
        self.assertEqual(len(samples), 93)

    def test_click_while_pillow_appears_then_wake_exactly_once(self):
        p = self.player()
        p.play("sleep", 0)
        self.tick(p, 2.8)
        p.tap(2.8)
        self.assertTrue(p.wake_pending)
        self.tick(p, 5.48)
        self.assertEqual(p.key, "sleep")
        self.tick(p, 5.5)
        self.assertEqual(p.key, "wake")
        self.assertFalse(p.wake_pending)
        self.tick(p, 10)
        self.assertEqual(p.key, "idle")
        self.assertEqual(p.bag.todo, [])
        p.play("sleep", 20)
        self.tick(p, 35)
        p.play("fan", 35)
        self.assertEqual(p.key, "wake")
        self.tick(p, 40)
        self.assertEqual(p.key, "fan")

    def test_drag_pillow_without_waking_and_relocate(self):
        p = self.player()
        p.play("sleep", 0)
        t = 5.5 + p.dream.first / 24 + 3
        self.tick(p, t)
        held = p.visual_at()
        self.assertEqual(held.key, "turn")
        p.drag(748, 461, t + 0.01)
        self.tick(p, t + 3)
        self.assertEqual(held, p.visual_at())
        p.drop(1550, -1410, t + 3, True)
        for j in range(1, 900):
            self.tick(p, t + 3 + j / 100)
            self.assertTrue(p.asleep)
            if not p.airborne:
                self.assertEqual(held, p.visual_at())
                break
        self.assertFalse(p.airborne)
        p.home(t + 12)
        self.assertTrue(p.asleep)
        p.switch_layout(Layout(NORMAL, 1, 130, self.lib), t + 12)
        self.assertEqual(held, p.visual_at())
        p.tap(t + 12)
        self.assertEqual(p.visual_at().key, "turnrise")
        self.tick(p, t + 18)
        self.assertEqual(p.key, "idle")

    def test_turn_at_desktop_edges_and_lookahead(self):
        for area in (NORMAL, (-1920, -450, 0, 582), (35, 0, 835, 650)):
            for edge in (0, 2):
                p = self.player(6, area, 175)
                p.x = p.layout.idle[edge]
                p.play("sleep", 0)
                t = 5.5 + p.dream.first / 24
                previous = None
                for i in range(-1, p.dream.ends[0] + 2):
                    self.tick(p, t + i / 24)
                    if previous:
                        self.assertEqual(p.visual_at(), previous)
                    previous = p.visual_at(1)
                    x, y, w, h = screen_rect(p)
                    self.assertTrue(
                        area[0] <= x and area[1] <= y and x + w <= area[2] and y + h <= area[3]
                    )
                self.assertTrue(p.asleep)

    def test_panic_keeps_time_even_when_pointer_stops(self):
        p = self.player()
        p.drag(700, 500, 0)
        for i in range(160):
            self.tick(p, i / 24)
            self.assertEqual(p.visual_at(), Frame("panic", panic_index(i, 0)))
        for i, s in enumerate((-1, -0.5, 0, 0.5, 1)):
            self.assertEqual(panic_index(8 + 48 * 7 + 10, s), 8 + i * 48 + 10)
        p.drag(718, 510, 7)
        p.drag(620, 510, 7.03)
        self.assertLess(p.swing, 0)
        p.pause_for(65)
        ref = p.visual_at()
        self.tick(p, 72.03)
        self.assertEqual(ref, p.visual_at())
        p.drop(0, 0, 72.03, False)
        self.assertEqual(p.key, "land")
        self.assertEqual(p.visual_at().key, "settle")
        self.assertLess(p.visual_at().index + SETTLE - 1, SETTLE_LENGTH)
        self.assertEqual(p.visual_at(SETTLE), Frame("land", SETTLE))

    def simulate(self, p, t, vx, vy, bounce=True):
        p.drop(vx, vy, t, bounce)
        b = p.flight
        keys = []
        seen = []
        edges = []
        for j in range(1, 1601):
            self.tick(p, t + j / 100)
            edges.extend(p.events)
            if p.visual_at().key not in seen:
                seen.append(p.visual_at().key)
            if not keys or keys[-1] != p.key:
                keys.append(p.key)
            if p.key == "idle":
                break
        self.assertEqual(p.key, "idle")
        return b, keys, seen, edges

    def test_slow_drop_does_not_count_residual_bounces(self):
        p = self.player()
        p.drag(830, 870, 1)
        b, keys, _, edges = self.simulate(p, 1.5, 0, 0)
        self.assertGreaterEqual(edges.count("bottom"), 3)
        self.assertEqual(b.impacts.count, 0)
        self.assertEqual(keys, ["carry", "land", "idle"])
        self.assertEqual(p.y, p.layout.floor)
        p.drag(650, 620, 10)
        b, keys, _, _ = self.simulate(p, 11, 1800, -1350, False)
        self.assertIsNone(b)
        self.assertEqual(keys, ["land", "idle"])
        self.assertEqual((p.x, p.y), (650, 620))

    def test_throw_dizzy_then_resets(self):
        p = self.player()
        p.drag(750, 410, 1)
        b, keys, seen, edges = self.simulate(p, 2, -1300, -1750)
        self.assertGreaterEqual(b.impacts.count, 2)
        self.assertTrue({"top", "left", "bottom"} <= set(edges))
        self.assertEqual(keys, ["carry", "situp", "idle"])
        spin = "situpL" if b.impact_vx < 0 else "situp"
        self.assertEqual(seen, ["panic", "stunned", "seatin", spin, "idle"])
        p.drag(930, 910, 14)
        b, keys, _, _ = self.simulate(p, 15, 0, 0)
        self.assertFalse(b.impacts.dizzy)
        self.assertNotIn("situp", keys)

    def test_multiple_impacts_between_ticks(self):
        totals = []
        for dt in (1 / 240, 1 / 60, 0.37, 1.2, 9):
            b = Motion(110, 355, -1830, -1200, 216)
            for i in range(3000):
                b.step(dt, (90, 225, 640, 975))
                if b.resting:
                    break
            self.assertTrue(b.resting)
            totals.append(b.impacts.count)
        self.assertEqual(len(set(totals)), 1, totals)
        self.assertGreaterEqual(totals[0], 3)

    def test_held_bumps_need_separation_not_jitter(self):
        p = self.player()
        p.drag(500, 530, 1)
        p.drag(-5, 530, 1.08)
        for i in range(1, 50):
            p.drag(-10 + i % 4, 530, 1.08 + i * 0.01)
        self.assertEqual(p.drag_hits.strikes, 1)
        p.drag(410, 530, 1.65)
        p.drag(0, 530, 1.71)
        p.drag(760, 910, 1.97)
        self.assertEqual(p.drag_hits.strikes, 2)
        b, keys, _, _ = self.simulate(p, 2, 0, 0)
        self.assertFalse(b.impacts.dizzy)
        self.assertIn("situp", keys)

    def test_action_waits_for_standing_and_redrag_cancels(self):
        p = self.player()
        p.drag(200, 280, 1)
        p.drop(-1400, -1200, 1.5, True)
        p.advance(1.64)
        self.assertTrue(p.flight.impacts.dizzy)
        p.play("wave", 1.64)
        for j in range(1, 1551):
            self.tick(p, 1.64 + j / 100)
            self.assertNotEqual(p.key, "land")
            if p.key == "wave":
                break
        self.assertEqual(p.key, "wave")
        p.drag(200, 280, 10)
        p.drop(-1400, -1200, 10.5, True)
        self.tick(p, 10.72)
        self.assertTrue(p.flight.impacts.dizzy)
        p.drag(940, 875, 10.73)
        b, keys, _, _ = self.simulate(p, 11, 0, 0)
        self.assertFalse(b.impacts.dizzy)
        self.assertNotIn("situp", keys)


if __name__ == "__main__":
    unittest.main(verbosity=2)
