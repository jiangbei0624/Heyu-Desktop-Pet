"""V3.1.10 first-contact regression checks. Use the real exported RGB and alpha."""

import sys
import unittest
from pathlib import Path
from random import Random

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))
from engine import Frame, Player, screen_rect
from library import Library
from reactions import (
    ORBIT_PERIOD,
    ORBIT_RATE,
    RECOVER,
    SEATED,
    SINK_AT,
    SIT_FPS,
    SIT_LENGTH,
    STUN_RATE,
    SWAY_END,
    SWAY_START,
    TOUCH_FRAMES,
    TOUCH_LENGTH,
    landing_offset,
    panic_index,
    render_index,
)
from renderer import Frames
from settings import Layout


class Surface:
    def show(self, data, w, h, x, y):
        assert len(data) == w * h * 4
        self.alpha = data[3::4]
        self.w, self.h = w, h
        self.move(x, y)

    def move(self, x, y):
        self.x, self.y = x, y


class Impact(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Library(BASE / "src" / "assets")

    def pet(self, zoom=90, area=(0, 0, 1920, 1032)):
        return Player(self.lib, Layout(area, 1, zoom, self.lib), 0, Random(91))

    def hit(self, p, t=0):
        left, top, right, bottom = p.motion_bounds
        p.drag(right - 64, top + 145, t)
        p.drop(1300, -275, t + 0.5, True)
        p.advance(t + 0.53, False)
        self.assertIsNone(p.daze)
        p.advance(t + 0.55, False)
        self.assertEqual(p.events, ("right",))
        self.assertTrue(p.airborne)
        self.assertEqual(p.visual_at().key, "stunned")
        self.assertEqual(p.visual_at().index, panic_index(int(0.55 * 24), p.swing))
        return t + 0.55

    def floor(self, p, t):
        before = p.daze
        for i in range(1, 1441):
            t += 1 / 120
            p.advance(t, False)
            if not p.airborne:
                self.assertIn("bottom", p.events)
                self.assertEqual(p.key, "situp")
                self.assertEqual(p.visual_at().key, "seatin")
                return t
            if before is None and p.daze:
                self.assertIn("bottom", p.events)
                before = p.daze
            self.assertIs(p.daze, before)
            self.assertEqual(p.visual_at().key, "stunned" if before else "panic")
            if before:
                self.assertFalse(before.phrase)
        self.fail("never landed")

    def test_balance_at_60hz_crosses_the_contact_bank_without_skipping_a_pose(self):
        self.assertEqual(SIT_FPS, ORBIT_RATE)
        self.assertEqual(SIT_FPS, 60)
        self.assertEqual(self.lib["seatin"].fps, SIT_FPS)
        self.assertEqual(len(self.lib["seatin"].cells), TOUCH_LENGTH)
        self.assertEqual(SWAY_END - SWAY_START, 122)
        for direction in (-1, 1):
            p = self.pet()
            p.drag(960 - 320 * direction, 510, 0)
            p.drop(0, 1400, 0.4, True)
            t = self.floor(p, 0.4)
            offset = p.visual_at().index
            observed = []
            for i in range(SWAY_END + 1):
                now = t + i / SIT_FPS
                p.advance(now, False)
                visual = p.visual_at()
                if i < TOUCH_FRAMES:
                    self.assertEqual(visual, Frame("seatin", offset + i))
                else:
                    self.assertEqual(visual, Frame(p.daze.fall_clip, i))
                    observed.append(visual.index)
                if i >= SWAY_START:
                    # A draw that ended right after the next deadline should
                    # not insert a second refresh interval into the turn.
                    self.assertEqual(p.next_ms(now + 0.017), 1)
                    self.assertEqual(p.next_ms(now + 0.004), 13)
            self.assertEqual(observed, list(range(TOUCH_FRAMES, SWAY_END + 1)))

    def test_single_wall_triggers_before_landing(self):
        p = self.pet()
        t = self.hit(p)
        before = p.daze
        self.assertGreater(p.layout.floor - p.y, 200)
        ground = self.floor(p, t)
        self.assertIs(p.daze, before)
        self.assertEqual(p.y, p.layout.floor)
        pose = p.daze.air_index(ground, p.swing)
        self.assertEqual(p.visual_at(), Frame("seatin", landing_offset(pose, TOUCH_FRAMES)))
        self.assertEqual(p.visual_at(TOUCH_FRAMES), Frame(p.daze.fall_clip, TOUCH_FRAMES))
        self.assertNotIn(p.key, ("land", "idle"))
        self.assertIn(p.daze.phrase, self.lib.thoughts)
        self.assertEqual(RECOVER - SEATED, self.lib["situp"].fps)

    def test_orbit_never_restarts_between_impacts(self):
        p = self.pet()
        p.drag(1520, 338, 0)
        p.drop(1540, -1110, 0.5, True)
        seen = set()
        saved = None
        floors = 0
        for j in range(1200):
            now = 0.5 + j / 120
            p.advance(now, False)
            seen.update(p.events)
            floors += p.events.count("bottom")
            if seen:
                self.assertIsNotNone(p.daze)
                if saved is None:
                    saved = p.daze
                self.assertIs(p.daze, saved)
                self.assertEqual(p.daze.phase(now), int((now - saved.start) * ORBIT_RATE + 1e-7))
            if not p.airborne:
                break
        self.assertTrue({"top", "right", "bottom"} <= seen)
        self.assertGreaterEqual(floors, 4)
        self.assertEqual(p.key, "situp")

    def test_single_held_strike_and_menu_pause(self):
        p = self.pet()
        p.drag(540, 720, 0.05)
        p.drag(-34, 650, 0.15)
        self.assertEqual(p.drag_hits.strikes, 1)
        self.assertEqual(p.visual_at().key, "stunned")
        p.advance(0.53)
        before = p.visual_at(), p.daze.phase(0.53)
        p.pause_for(21)
        p.advance(21.53)
        self.assertEqual((p.visual_at(), p.daze.phase(21.53)), before)
        p.drop(0, 0, 21.54, True)
        self.floor(p, 21.54)

    def test_disabled_and_sleeping_are_exempt(self):
        p = self.pet()
        p.drag(440, 570, 0.1, bounce=False)
        p.drag(-10, 520, 0.2, bounce=False)
        self.assertIsNone(p.daze)
        p.drop(2000, -2000, 0.2, False)
        self.assertEqual(p.key, "land")
        p.play("sleep", 2)
        p.advance(10, False)
        p.drag(550, 480, 10.05)
        p.drag(-80, 340, 10.12)
        p.drop(-1400, -1080, 10.2, True)
        for j in range(600):
            p.advance(10.2 + j / 100)
            self.assertTrue(p.asleep)
            self.assertIsNone(p.daze)
        self.assertFalse(p.airborne)

    def test_thoughts_draw_without_replacement(self):
        p = self.pet()
        words = tuple(self.lib.thoughts)
        self.assertEqual(len(set(words)), 12)
        spoken = []
        for j in range(len(words) * 2):
            t = j * 15
            p.drag(770, 535, t)
            p.drop(0, 1280, t + 0.6, True)
            ground = self.floor(p, t + 0.6)
            phrase = p.daze.phrase
            spoken.append(phrase)
            for i in range(SIT_LENGTH):
                p.advance(ground + i / SIT_FPS, False)
                self.assertEqual(p.daze.phrase, phrase)
                self.assertEqual(p.key, "situp")
            p.advance(ground + SIT_LENGTH / SIT_FPS, False)
            self.assertIsNone(p.daze)
            self.assertEqual(p.key, "idle")
        self.assertEqual(p.bag.todo, [])
        self.assertCountEqual(spoken[:12], words)
        self.assertCountEqual(spoken[12:], words)
        self.assertTrue(all(a != b for a, b in zip(spoken, spoken[1:])))

    def test_overlay_does_not_shift_body_and_is_inside_work_area(self):
        v = Frames(self.lib)
        surface = Surface()
        try:
            for area, zoom in [
                ((0, 0, 1920, 1032), 90),
                ((-1600, -280, 0, 610), 200),
                ((30, 80, 650, 520), 60),
                ((0, 0, 420, 660), 200),
            ]:
                p = self.pet(zoom, area)
                left, top, right, bottom = p.motion_bounds
                for x in (left, (right + left) / 2, right):
                    p.drag(x, top + 14, 0)
                    p.drop(0, -600, 0.3, True)
                    for j in range(1, 120 * 16):
                        t = 0.3 + j / 120
                        p.advance(t, False)
                        if p.key == "idle":
                            break
                        if j % 4:
                            continue
                        stable = p.x, p.y, p.actor
                        raw = screen_rect(p)
                        v.show(p, surface)
                        self.assertEqual(stable, (p.x, p.y, p.actor))
                        x0, y0, w, h = surface.x, surface.y, surface.w, surface.h
                        self.assertTrue(
                            x0 >= area[0]
                            and y0 >= area[1]
                            and x0 + w <= area[2]
                            and y0 + h <= area[3],
                            (t, p.frame, area, (x0, y0, w, h)),
                        )
                        self.assertGreaterEqual(w, raw[2])
                        self.assertGreaterEqual(h, raw[3])
                        self.assertEqual(surface.alpha[0], 0)
                        stamps = v.effects.layers(p, raw)
                        kinds = [i.key[0] for i in stamps]
                        if p.key == "situp" and SEATED + 2 <= p.frame.index < RECOVER - 5:
                            self.assertEqual(kinds, ["ring", "thought"])
                        if p.key == "situp" and p.frame.index >= RECOVER + render_index(30):
                            self.assertEqual(kinds, [])
                    self.assertEqual(p.key, "idle")
        finally:
            v.close()

    def test_stagger_keeps_one_uninterrupted_orbit_until_seated(self):
        from impact_view import ImpactView

        fx = ImpactView(self.lib)
        try:
            for sign in (-1, 1):
                p = self.pet()
                p.drag(960 - 320 * sign, 510, 0)
                p.drop(0, 1400, 0.4, True)
                t = self.floor(p, 0.4)
                daze = p.daze
                self.assertEqual(daze.direction, sign)
                self.assertEqual(p.current.fps, 60)
                self.assertEqual(len(p.current.cells), SIT_LENGTH)
                self.assertEqual(SEATED, SINK_AT + render_index(9))
                phase = daze.phase(t)
                for i in range(SIT_LENGTH):
                    now = t + i / SIT_FPS
                    p.advance(now, False)
                    self.assertIs(p.daze, daze)
                    self.assertEqual(p.frame.index, i)
                    stickers = fx.layers(p, screen_rect(p))
                    keys = [s.key[0] for s in stickers]
                    if SWAY_START <= i <= SINK_AT:
                        self.assertEqual(keys, ["ring"])
                        self.assertEqual(stickers[0].key[1], (phase + i) % ORBIT_PERIOD)
                    if SEATED <= i < RECOVER:
                        self.assertIn("thought", keys)
                    if i >= RECOVER + render_index(30):
                        self.assertFalse(stickers)
        finally:
            fx.clear()

    def test_pause_resume_at_either_weight_transfer_and_the_final_step(self):
        p = self.pet()
        t = self.floor(p, self.hit(p))
        for i in (38, 49, 72, 89, 123, 137, SEATED):
            now = t + i / SIT_FPS
            p.advance(now, False)
            pose = p.visual_at(), p.actor, p.daze.phase(now)
            p.pause_for(7.59)
            t += 7.59
            now = t + i / SIT_FPS
            p.advance(now, False)
            self.assertEqual((p.visual_at(), p.actor, p.daze.phase(now)), pose)
        p.advance(t + SIT_LENGTH / SIT_FPS, False)
        self.assertEqual(p.key, "idle")

    def test_thought_stays_in_one_place_as_head_flops_to_each_side(self):
        from impact_view import ImpactView

        fx = ImpactView(self.lib)
        try:
            for w, h, zoom in [(1280, 664, 172), (540, 715, 175), (1920, 1032, 90)]:
                for sign in (-1, 1):
                    p = self.pet(zoom, (0, 0, w, h))
                    p.drag(w * 0.5 - 8 * sign, h * 0.54, 0)
                    p.drop(0, 1850, 0.5, True)
                    t = self.floor(p, 0.5)
                    self.assertEqual(p.daze.direction, sign)
                    for phrase in (
                        min(self.lib.thoughts, key=len),
                        max(self.lib.thoughts, key=len),
                    ):
                        p.daze.phrase = phrase
                        lanes = set()
                        for i in range(SEATED - 1, RECOVER + render_index(30)):
                            p.advance(t + i / SIT_FPS, False)
                            box = screen_rect(p)
                            stamp = fx.layers(p, box)[-1]
                            self.assertEqual(stamp.key[0], "thought")
                            lanes.add((stamp.y < 0, stamp.key[3]))
                        self.assertEqual(len(lanes), 1, (w, sign, phrase, lanes))
        finally:
            fx.clear()

    def test_ground_level_jitter_is_not_a_new_collision(self):
        for zoom in (60, 90, 115, 200):
            p = self.pet(zoom)
            x, y = p.actor
            # The lifted pose fits less closely to the floor than a standing pose.
            self.assertGreater(y, p.motion_bounds[-1])
            p.drag(x - 22, y + 7, 0.012)
            p.drag(x - 55, y + 9, 0.028)
            self.assertIsNone(p.daze)
            p.drop(0, 0, 0.2, True)
            p.advance(0.213, False)
            self.assertEqual(p.key, "land")
            self.assertFalse(p.drag_hits.strikes)
            # Still respond if she is lifted clear of the ground and slammed down.
            p.drag(x, y - 130, 2.0)
            p.drag(x, y + 12, 2.09)
            self.assertIsNotNone(p.daze)
            p.drop(0, 0, 2.1, True)
            p.advance(2.112, False)
            self.assertEqual(p.key, "situp")

    def test_tap_during_the_stumble_preserves_the_stand_up_animation(self):
        p = self.pet()
        ground = self.floor(p, self.hit(p))
        p.advance(ground + 0.65, False)
        old = p.daze
        choice = p.tap(ground + 0.65)
        self.assertIn(choice, self.lib.pool)
        self.assertEqual(p.queued, choice)
        for i in (
            42,
            64,
            72,
            100,
            123,
            SINK_AT,
            SINK_AT + 7,
            SEATED,
            SEATED + 22,
            RECOVER,
            RECOVER + 29,
            SIT_LENGTH - 1,
        ):
            p.advance(ground + i / SIT_FPS, False)
            self.assertIs(p.daze, old)
            self.assertEqual(p.key, "situp")
            self.assertEqual(p.frame.index, i)
        p.advance(ground + SIT_LENGTH / SIT_FPS, False)
        self.assertEqual(p.action, choice)
        self.assertIsNone(p.daze)
        self.assertIsNone(p.queued)

    def test_fall_follows_last_rebound_in_both_directions(self):
        for sign in (1, -1):
            p = self.pet()
            p.drag(960, 540, 0)
            p.drop(780 * sign, 850, 0.25, True)
            motion = p.flight
            ground = self.floor(p, 0.25)
            self.assertGreater(abs(motion.impact_vx), 30)
            variant = "situpL" if motion.impact_vx < 0 else "situp"
            self.assertEqual(p.daze.fall_clip, variant)
            self.assertEqual(p.visual_at(TOUCH_FRAMES), Frame(variant, TOUCH_FRAMES))
            x = p.daze.to_x
            for f in range(TOUCH_FRAMES, SIT_LENGTH):
                p.advance(ground + f / SIT_FPS, False)
                self.assertEqual(p.visual_at(), Frame(variant, f))
                self.assertAlmostEqual(p.x, x)
                self.assertEqual(p.offset, (0.0, 0.0))
                self.assertEqual(p.y, p.layout.floor)
                self.assertAlmostEqual(
                    screen_rect(p)[0], p.x + p.cell.left * p.layout.scale, delta=1.4
                )
            self.assertEqual(p.visual_at(1), Frame("idle", 0))
            p.advance(ground + SIT_LENGTH / SIT_FPS, False)
            self.assertEqual(p.key, "idle")

    def test_vertical_drop_turns_inward_and_stays_grounded_at_both_edges(self):
        for side in (0, 2):
            p = self.pet()
            p.drag(p.motion_bounds[side], 430, 0)
            p.drop(0, 1300, 0.35, True)
            ground = self.floor(p, 0.35)
            self.assertEqual(p.daze.direction, 1 if side == 0 else -1)
            for f in range(TOUCH_FRAMES, SINK_AT + 1):
                p.advance(ground + f / SIT_FPS, False)
                x, y, w, h = screen_rect(p)
                self.assertAlmostEqual(x, p.x + p.cell.left * p.layout.scale, delta=1.3)
                self.assertAlmostEqual(y + h, p.layout.floor, delta=4)
                self.assertGreaterEqual(x, p.layout.left - 2)
                self.assertLessEqual(x + w, p.layout.right + 2)

    def test_resize_pause_and_regrab_while_stumbling(self):
        p = self.pet()
        ground = self.floor(p, self.hit(p))
        t = ground + 46 / SIT_FPS
        p.advance(t, False)
        frame = p.visual_at()
        self.assertIn(frame.key, ("situp", "situpL"))
        self.assertNotEqual(p.actor[0], p.x)
        p.switch_layout(Layout((0, 0, 880, 655), 1, 120, self.lib), t)
        p.pause_for(16)
        p.advance(t + 16, False)
        self.assertEqual(frame, p.visual_at())
        self.assertEqual(p.y, p.layout.floor)
        p.play("wave", t + 16.01)
        self.assertEqual(p.queued, "wave")
        p.drag(350, 460, t + 16.03)
        self.assertIsNone(p.daze)
        self.assertIsNone(p.queued)
        self.assertEqual(p.visual_at().key, "panic")
        p.drop(0, 0, t + 16.1, False)
        p.advance(t + 18, False)
        self.assertEqual(p.key, "idle")

    def test_soft_and_hard_vertical_placements(self):
        p = self.pet()
        p.drag(870, 920, 0)
        p.drop(0, 0, 0.7, True)
        history = set()
        for j in range(1, 400):
            p.advance(0.7 + j / 120, False)
            history.add(p.visual_at().key)
            self.assertIsNone(p.daze)
        self.assertTrue({"settle", "land", "idle"} <= history)
        p.drag(870, 518, 5)
        p.drop(0, 820, 5.1, True)
        self.floor(p, 5.1)
        self.assertLess(p.daze.start, p.start)
        self.assertGreater(p.start - p.daze.start, 0.6)
        self.assertEqual(p.visual_at().key, "seatin")
        self.assertEqual(self.lib["stunned"].fps, STUN_RATE)
        self.assertEqual(len(self.lib["orbit"].cells), ORBIT_PERIOD)


if __name__ == "__main__":
    unittest.main(verbosity=2)
