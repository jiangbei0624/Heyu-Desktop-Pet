"""Deterministic checks for the reminder theme. No Tk, microphone or network."""

import sys
import unittest
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(ROOT))
from library import Library
from reminder_card import date_label, wrap
from valley import TYPEFACE, lettering, round_font
from valley_art import (
    BRICK,
    BROWN,
    COCOA,
    LEAF,
    MINT,
    OAT,
    PAPER,
    TAUPE,
    banner,
    button_image,
    card,
    rgb,
)


class Mono:
    @staticmethod
    def measure(s):
        return len(s)


def luminance(c):
    def linear(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4

    return sum(linear(v) * f for v, f in zip(rgb(c), (0.2126, 0.7152, 0.0722)))


class Readability(unittest.TestCase):
    def test_relative_dates_and_cross_year(self):
        base = datetime(2026, 12, 31, 14, 30)
        for days, local in ((-1, "昨天"), (0, "今天"), (1, "明天"), (2, "后天"), (4, "周一")):
            due = base + timedelta(days=days)
            s = date_label(due.timestamp(), base.timestamp())
            self.assertEqual(local, s[:2])
            self.assertEqual("2027年" in s, days > 0)
            self.assertIn("14:30 ", s)
            self.assertNotIn("14:30:00", s)
        self.assertIn(
            "14:30:08", date_label((base + timedelta(seconds=8)).timestamp(), base.timestamp())
        )

    def test_chinese_wrap(self):
        self.assertEqual(
            wrap("带上雨伞，还有鹤玉想吃的草莓蛋糕。", Mono, 14),
            ["带上雨伞，", "还有鹤玉想吃的草莓蛋糕。"],
        )
        self.assertEqual(wrap("喝水\n\n再看书", Mono, 8), ["喝水", "", "再看书"])
        for s in (
            "记得带上，耳机。",
            "把果汁放进保温箱，别忘记酸奶。",
            "归还借来的《小王子》。",
            "取件 12345 号",
        ):
            for width in (4, 6, 8, 10, 18):
                rows = wrap(s, Mono, width)
                self.assertTrue(all(len(x) <= width for x in rows), rows)
                self.assertEqual("".join(rows), s)
                self.assertTrue(all(not x.startswith(("，", "。", "、", "！")) for x in rows), rows)

    def test_legible_colors(self):
        for ink, fill in [
            (BROWN, PAPER),
            (COCOA, OAT),
            (TAUPE, PAPER),
            (LEAF, MINT),
            (BRICK, "#ffe6d7"),
            (LEAF, "#d9efca"),
            ("#593e21", "#ffca53"),
            ("#5d4024", "#ffda75"),
        ]:
            ratio = (luminance(fill) + 0.05) / (luminance(ink) + 0.05)
            self.assertGreaterEqual(ratio, 4.5, (ink, fill, ratio))

    def test_font_fallback(self):
        self.assertTrue(TYPEFACE.is_file())
        self.assertIn("Heyu Trial Rounded", round_font(16).getname()[0])
        self.assertTrue((ROOT / "licenses" / "ResourceHanRounded.txt").is_file())
        self.assertIsNone(lettering("麤龘", 22, BROWN, 240))
        self.assertIsNone(lettering("喝水🍵", 22, BROWN, 240))
        self.assertIsNone(lettering("放不下的标题", 22, BROWN, 12))
        pic = lettering("去图书馆取书", 22, BROWN, 240)
        self.assertLessEqual(pic.width, 240)
        self.assertGreater(pic.height, 18)


class Artwork(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Library(ROOT / "assets")

    def test_transparent_corners_and_opaque_center(self):
        for pose in ("wave", "bow", "curious", "heart", "fan"):
            img = card(self.lib[pose], pose, 438, 214, 438, 214)
            mask = img.getchannel("A")
            self.assertEqual(mask.size, (438, 214))
            self.assertEqual(mask.getpixel((0, 0)), 0)
            self.assertEqual(mask.getpixel((437, 213)), 0)
            self.assertEqual(mask.getpixel((200, 100)), 255)
            self.assertTrue(mask.crop((10, 0, 145, 14)).getbbox())
        self.assertEqual(banner(self.lib["fan"], "fan", 492, 89, 984, 178).size, (984, 178))

    def test_focus_and_press_feedback(self):
        for style in ("leaf", "rose", "sun", "oat", "soft"):
            frames = [
                button_image(200, 48, 200, 48, style, state, focus).tobytes()
                for state, focus in (
                    ("normal", False),
                    ("hover", False),
                    ("down", False),
                    ("normal", True),
                )
            ]
            self.assertEqual(len(set(frames)), 4, style)


if __name__ == "__main__":
    unittest.main()
