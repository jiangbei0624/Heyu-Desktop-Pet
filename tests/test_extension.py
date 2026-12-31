"""Round trip of an optional action without changing the built-in library."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "tools"))
from add_action import build
from library import load


class AddAction(unittest.TestCase):
    def test_external(self):
        assets = base / "src" / "assets"
        wave = load(assets, dict(key="wave"))
        with tempfile.TemporaryDirectory() as t:
            folder = Path(t)
            new = folder / "actions"
            still = wave.read(27)
            for i in (2, 1, 12):
                still.save(folder / f"{i}.png")
            f, meta = build(folder, new, "test_pet", "扩展测试", 30, preview=1)
            clip = load(new, json.loads(meta.read_text("utf8")), external=True)
            self.assertEqual((clip.title, len(clip.cells), clip.fps), ("扩展测试", 3, 30))
            self.assertTrue(clip.exposed)
            self.assertAlmostEqual(clip.duration, 0.1)
            self.assertEqual(clip.read(2).mode, "RGBA")
            with self.assertRaises(FileExistsError):
                build(folder, new, "test_pet", "同名动作")
            with self.assertRaises(ValueError):
                build(folder, new, "../trip", "路径测试")
            with self.assertRaises(ValueError):
                load(new, dict(key="test_pet", kind="chase"), external=True)
            with f.open("r+b") as stream:
                stream.truncate(12)
            with self.assertRaises(ValueError):
                load(new, dict(key="test_pet"), external=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
