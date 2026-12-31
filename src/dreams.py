"""Shared timing for Blender poses and the desktop sleep player, in 24 fps ticks."""

from bisect import bisect_right

PERIOD = 108
ROLL_IN = 54
ROLL_OUT = 162
RETURN = 24
LINK = 6
# Full sampling during large angular changes. Small breaths can share a transition.
POSES = tuple(
    [
        0,
        4,
        7,
        9,
        *range(10, 40),
        42,
        46,
        50,
        *range(54, 162, 6),
        162,
        166,
        169,
        172,
        *range(174, 204),
        206,
        210,
        213,
        215,
    ]
)
RISE_LENGTH = RETURN + LINK * len(POSES)


def target(i):
    """Closest stage along the shared return to the side, after the six blending poses."""
    if i >= 170:
        return min(RETURN, round((i - 170) * 23 / 45) + 4)
    marks = (
        (0, 24),
        (8, 24),
        (12, 20),
        (15, 16),
        (18, 13),
        (21, 11),
        (24, 8),
        (28, 6),
        (32, 4),
        (37, 3),
        (169, 3),
    )
    for (x, a), (y, b) in zip(marks, marks[1:]):
        if x <= i <= y:
            return round(a + (b - a) * (i - x) / (y - x))
    return 3


def wake_route(turn_index):
    sample = min(range(len(POSES)), key=lambda n: abs(POSES[n] - turn_index))
    first = RETURN + sample * LINK
    return (*range(first, first + LINK), *range(target(POSES[sample]), RETURN))


class Dream:
    """A bounded schedule. The pillow and star are never rematerialized mid-sleep."""

    def __init__(self, rng):
        self.first = rng.randint(2, 3) * PERIOD
        self.starts = []
        self.ends = []
        cursor = 0
        for _ in range(32):
            self.starts.append(cursor)
            cursor += rng.randint(2, 4) * PERIOD
            self.ends.append(cursor)
            cursor += rng.randint(5, 10) * PERIOD
        self.cycle = cursor

    def turn_at(self, tick):
        if tick < self.first:
            return None
        t = (tick - self.first) % self.cycle
        k = bisect_right(self.starts, t) - 1
        if t >= self.ends[k]:
            return None
        i = t - self.starts[k]
        if i < ROLL_IN:
            return i
        remaining = self.ends[k] - t
        if remaining <= ROLL_IN:
            return 2 * PERIOD - remaining
        return ROLL_IN + (i - ROLL_IN) % PERIOD
