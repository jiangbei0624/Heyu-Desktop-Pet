"""Check phrases on the actual motion clips, independently of the task bar."""

import sys
import unittest
from pathlib import Path
from random import Random

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))
from dialogue import Dialogue
from dialogue_view import DialogueView
from engine import Player, screen_rect
from library import Library
from settings import Layout


class Lines(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Library(BASE / "src" / "assets")

    def pet(self, area=(0, 0, 1920, 1032), dpi=1, zoom=90):
        return Player(self.lib, Layout(area, dpi, zoom, self.lib), 0, Random(8))

    def test_all_selectable_actions_have_one_caption(self):
        pre_rendered = {"curious", "stomp"}
        self.assertEqual(pre_rendered, set(self.lib.pool) - set(self.lib.dialogue))
        self.assertEqual(set(self.lib.dialogue) - set(self.lib.pool), {"panic", "wake", "turn"})
        for key, cue in self.lib.dialogue.items():
            self.assertGreaterEqual(len(cue.lines), 5)
            if key in ("panic", "wake", "turn"):
                continue
            p = self.pet()
            p.play(key, 1)
            fps = p.current.fps
            self.assertIsNone(p.dialogue.visible(p))
            first = None
            for i in (cue.start - 1, cue.start + 2, cue.end - 1, cue.end):
                p.advance(1 + i / fps, False)
                shown = p.dialogue.visible(p)
                self.assertEqual(bool(shown), cue.start <= i < cue.end, key)
                if shown:
                    first = first or shown[0]
                    self.assertIs(first, shown[0])
                    self.assertIn(first.words, cue.lines)

    def test_decks_do_not_change_the_action_sequence(self):
        rng = Random(14)
        before = rng.getstate()
        speech = Dialogue(self.lib.dialogue, rng)
        for key, cue in self.lib.dialogue.items():
            words = [speech.choose(key).words for _ in range(10)]
            self.assertEqual(set(words[:5]), set(cue.lines))
            self.assertEqual(set(words[5:]), set(cue.lines))
            self.assertTrue(all(a != b for a, b in zip(words, words[1:])))
        self.assertEqual(before, rng.getstate())
        p = self.pet()
        stamps = DialogueView(self.lib)
        p.play("wave", 1)
        p.advance(2, False)
        anchor = screen_rect(p)
        line = p.dialogue.visible(p)
        self.assertTrue(stamps.layers(p, anchor))
        p.pause_for(40)
        p.advance(42, False)
        self.assertEqual(line, p.dialogue.visible(p))
        self.assertEqual(anchor, screen_rect(p))
        p.play("curious", 42)
        p.advance(44, False)
        self.assertEqual(stamps.layers(p, screen_rect(p)), [])

    def test_bubble_avoids_edges_and_does_not_move_her(self):
        for area, dpi, zoom in (
            ((-1920, -100, 0, 932), 1, 90),
            ((0, 0, 420, 660), 1.5, 200),
            ((20, 30, 710, 480), 1, 60),
            ((0, 0, 2200, 1310), 2, 150),
        ):
            for side in (0, 2):
                view = DialogueView(self.lib)
                for k in set(self.lib.pool) - {"stomp", "curious"}:
                    p = self.pet(area, dpi, zoom)
                    p.x = p.layout.idle[side]
                    p.play(k, 1)
                    cue = self.lib.dialogue[k]
                    clip = p.current
                    for i in range(cue.start + 2, cue.end - 2, 4):
                        p.advance(1 + i / clip.fps, False)
                        raw = screen_rect(p)
                        before = (p.actor, p.x, p.y, p.visual_at())
                        stamps = view.layers(p, raw)
                        self.assertEqual(len(stamps), 1, (i, k))
                        st = stamps[0]
                        x = raw[0] + st.x
                        y = raw[1] + st.y
                        self.assertTrue(
                            area[0] <= x
                            and x + st.img.width <= area[2]
                            and area[1] <= y
                            and y + st.img.height <= area[3],
                            (k, i, area, x, y),
                        )
                        self.assertEqual(before, (p.actor, p.x, p.y, p.visual_at()))
                        self.assertEqual(raw, screen_rect(p))

    def test_drag_yields_to_stars_and_flight(self):
        p = self.pet()
        p.drag(950, 600, 1)
        p.advance(1.45, False)
        line = p.dialogue.visible(p)
        self.assertEqual(line[0].key, "panic")
        p.drag(1070, 440, 1.5)
        self.assertIs(line[0], p.dialogue.visible(p)[0])
        p.drop(1500, -50, 1.53, True)
        self.assertIsNone(p.dialogue.visible(p))
        for i in range(1, 780):
            p.advance(1.53 + i / 60, False, tricks=False)
            self.assertIsNone(p.dialogue.visible(p))
            if p.key == "idle":
                break

    def test_one_dream_and_one_wake_caption(self):
        p = self.pet()
        p.play("sleep", 1)
        t = 1 + (p.current.loop_from + p.dream.first) / p.current.fps
        p.advance(t - 0.3, False)
        self.assertIsNone(p.dialogue.visible(p))
        p.advance(t + 1, False)
        self.assertEqual(p.dialogue.visible(p)[0].key, "turn")
        p.advance(t + 3, False)
        self.assertIsNone(p.dialogue.visible(p))
        t += p.dream.starts[1] / p.current.fps + 1
        p.advance(t, False)
        self.assertEqual(p.visual_at().key, "turn")
        self.assertIsNone(p.dialogue.visible(p))
        p.tap(t)
        self.assertTrue(p.wake_prefix)
        self.assertIsNone(p.dialogue.visible(p))
        p.advance(t + (len(p.wake_prefix) + 38) / 24, False)
        self.assertEqual(p.dialogue.visible(p)[0].key, "wake")


if __name__ == "__main__":
    unittest.main()
