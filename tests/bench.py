"""Measure the actual decoder, cache, motion and frame pacing on a real-time timeline.
No Windows surface is shown. A future machine may give different timings.
"""

import sys
import time
from pathlib import Path
from random import Random
from statistics import quantiles

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "src"))
from engine import Player
from library import Library
from renderer import Frames
from settings import Layout


class Surface:
    def show(self, pixels, w, h, x, y):
        assert w * h * 4 == len(pixels)

    def move(self, x, y):
        pass


def check(lib, zoom):
    controller = Player(lib, Layout((0, 0, 1920, 1032), 1, zoom, lib), 0, Random(118))
    controller.x = controller.layout.idle[0]
    renderer = Frames(lib)
    surface = Surface()
    controller.play("chase", 0)
    start = time.perf_counter()
    cost = []
    missed = 0
    try:
        for i in range(240):
            when = i / 48
            delay = start + when - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            t = time.perf_counter()
            controller.advance(when, False)
            renderer.show(controller, surface)
            end = time.perf_counter()
            cost.append((end - t) * 1000)
            if end > start + (i + 1) / 48:
                missed += 1
            assert renderer.memory <= renderer.limit
        print(
            "Zoom",
            zoom,
            "48 fps, 240 frames. CPU-side presentation p95",
            round(quantiles(cost, n=20)[18], 2),
            "ms. Missed deadlines",
            missed,
            "cache MiB",
            round(renderer.memory / 2**20, 2),
            flush=True,
        )
    finally:
        renderer.close()


if __name__ == "__main__":
    if "draft" in sys.argv:
        from pilot import subset

        lib = subset()
    else:
        lib = Library(base / "src" / "assets")
    for value in (100, 200):
        check(lib, value)
