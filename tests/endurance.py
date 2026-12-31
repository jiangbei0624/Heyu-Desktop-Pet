"""Run the real, default five-minute idle clock and actual RGBA decoder off-screen.
No system input, sound or user's settings are needed. Ends after the first
complete roll-away and a click during the second roll, including wake and reset.
"""

import sys
import time
from pathlib import Path
from random import Random

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "src"))
from engine import Player
from library import Library
from renderer import Frames
from settings import DEFAULT_SLEEP, Layout


class Surface:
    def __init__(self):
        self.draws = 0
        self.moves = 0

    def show(self, data, w, h, x, y):
        assert len(data) == 4 * w * h
        self.draws += 1
        self.move(x, y)

    def move(self, x, y):
        self.moves += 1
        assert 0 <= x < 1920 and 0 <= y < 1032


def test():
    lib = Library(BASE / "src" / "assets")
    surf = Surface()
    frames = Frames(lib)
    layout = Layout((0, 0, 1920, 1032), 1, 90, lib)
    start = time.monotonic()
    p = Player(lib, layout, start, Random(12))
    p.set_clip("wave", start)
    previous = None
    changed = []
    bed = None
    touched = False
    turns = 0
    start_turn = None
    until = 60 * DEFAULT_SLEEP
    try:
        while time.monotonic() - start < until + 145:
            now = time.monotonic()
            elapsed = now - start
            p.advance(now)
            f = p.visual_at()
            if f.key != previous:
                print(round(elapsed, 3), f.key, f.index, round(p.x), round(p.y), flush=True)
                if f.key == "sleep" and bed is None:
                    bed = elapsed
                    assert until <= bed < until + 1
                if f.key == "turn":
                    turns += 1
                    start_turn = now
                previous = f.key
                changed.append(f.key)
            if bed is not None and not touched:
                assert p.in_bed
                if turns == 2 and now - start_turn > 3.1:
                    assert p.asleep
                    assert p.tap(now) == "wake" and p.visual_at().key == "turnrise"
                    touched = True
            frames.show(p, surf)
            assert frames.memory <= frames.limit
            if touched and p.key == "idle":
                break
            time.sleep(max(0.001, p.next_ms(time.monotonic()) / 1000))
    finally:
        frames.close()
    assert touched and p.key == "idle"
    assert changed[-6:] == ["turn", "sleep", "turn", "turnrise", "wake", "idle"], changed[-6:]
    assert not {"chase", "chaseL"}.intersection(changed)
    assert set(lib.steps).intersection(changed)
    assert set(p.routine.poses.pool).intersection(changed)
    assert p.bag.todo == []
    print(
        "WALL CLOCK PASS",
        round(bed, 3),
        "seconds to bed,",
        turns,
        "turns,",
        surf.draws,
        "images,",
        surf.moves,
        "moves",
    )


if __name__ == "__main__":
    test()
