"""Container checks. For the source comparison run this script with --full."""

import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from random import Random
from statistics import mean

from PIL import ImageChops, ImageStat

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "src"))
from animation_pages import clear, entries
from library import Library


class Packets(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lib = Library(base / "src/assets")

    def test_library_complete(self):
        self.assertEqual(len(self.lib), 32)
        self.assertEqual(sum(len(c.cells) for c in self.lib.values()), 6413)
        self.assertEqual(len([c for c in self.lib.values() if c.exposed]), 15)
        for k, c in self.lib.items():
            self.assertTrue(c.cells[0].page, k)
            self.assertEqual(c.cells[-1].offset + c.cells[-1].length, c.path.stat().st_size)
            for x in c.cells:
                self.assertTrue(x.page.index < x.page.count <= 48)

    def test_bad_index(self):
        row = [1, 1, 0, 0, 6, 6, 0, 0]
        for table in (
            [[2, 100, 7, 7]],
            [[0, 100, 7, 7]],
            [[1, 5, 7, 7]],
            [[1, 33, 6, 6]],
            [],
            None,
        ):
            with self.assertRaises(ValueError):
                list(entries([row], table))
        with self.assertRaises(ValueError):
            list(entries([row, row], [[1, 32, 7, 7]]))

    def test_seeks(self):
        clip = self.lib["chase"]
        ids = [0, 1, 5, 14, 17, 26, 27, 28, 29, 30, 156, 488 - 2]
        refs = {n: clip.read(n).tobytes() for n in ids}
        clear()
        queries = ids * 3
        Random(173).shuffle(queries)
        with ThreadPoolExecutor(2) as pool:
            for n, image in zip(queries, pool.map(clip.read, queries)):
                self.assertEqual(image.mode, "RGBA")
                self.assertEqual(image.tobytes(), refs[n], n)
                image.paste((0, 0, 0, 0), (0, 0, *image.size))
        clear()


def full():
    """Read every native frame; compare anchors and reconstructed pixels to the PNG."""
    if not os.environ.get("HEYU_REFERENCE"):
        raise SystemExit("Set HEYU_REFERENCE to the optional original render project first.")
    reference = Path(os.environ["HEYU_REFERENCE"])
    previous = Library(reference / "src/assets")
    compact = Library(base / "src/assets")
    sys.path.insert(0, str(base / "tools"))
    from pack_small import pixel_frame

    errors = []
    outline = []
    tops = []
    pops = []
    for key, c in compact.items():
        old = previous[key]
        assert (c.fps, len(c.cells), c.preview) == (old.fps, len(old.cells), old.preview)
        for i, (a, b) in enumerate(zip(c.cells, old.cells)):

            def coords(v):
                return (v.left, v.top, v.w, v.h, v.travel, v.actor, v.crown)

            assert coords(a) == coords(b)
            im = c.read(i)
            ref = pixel_frame(reference / "frames", key, i, coords(b))
            assert im.size == ref.size and im.mode == ref.mode == "RGBA"
            mask = im.getchannel("A")
            refmask = ref.getchannel("A")
            assert mask.getextrema() == (0, 255)
            err = ImageStat.Stat(
                ImageChops.difference(im.convert("RGB"), ref.convert("RGB")),
                refmask.point([0] * 200 + [255] * 56),
            )
            errors.append(mean(err.mean))
            outline.append(ImageStat.Stat(ImageChops.difference(mask, refmask)).mean[0])
            # Fraction of the silhouette with a different 50% opacity classification.
            tab = [0] * 128 + [255] * 128
            diff = ImageChops.difference(mask.point(tab), refmask.point(tab)).histogram()[255]
            pops.append(diff / max(1, refmask.point(tab).histogram()[255]))
            tops.append((pops[-1], key, i))
        print(key, len(c.cells), flush=True)
    print(
        "verified",
        len(errors),
        "frames, color MAE",
        round(mean(errors), 3),
        "alpha MAE",
        round(mean(outline), 3),
        "mean outline diff %",
        round(100 * mean(pops), 4),
        "worst",
        sorted(tops)[-3:],
    )
    assert len(errors) == 6413 and mean(errors) < 3 and mean(outline) < 0.3 and max(pops) < 0.012


if __name__ == "__main__":
    if "--full" in sys.argv:
        full()
    else:
        unittest.main()
