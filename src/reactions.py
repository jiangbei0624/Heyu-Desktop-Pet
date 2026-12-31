"""Timing for drag reactions and the hard-impact rule, independent of the renderer."""

from dataclasses import dataclass
from math import floor

CATCH = 8
BANKS = 5
CYCLE = 48
PANIC_LENGTH = CATCH + BANKS * CYCLE
STUN_RATE = 18
# Authoring units in the V3.1 poses and ordinary soft landings.
POSE_RATE = 36
SETTLE = 6
SETTLE_LENGTH = (CATCH + CYCLE) * SETTLE
SIT_FPS = 60
ORBIT_RATE = SIT_FPS
ORBIT_PERIOD = 80
SINK_POSE = 76


def pose_time(i):
    """Landing render sample -> original bone-key time, without resampling images."""
    return i * POSE_RATE / SIT_FPS


def render_index(pose):
    return round(pose * SIT_FPS / POSE_RATE)


TOUCH_FRAMES = render_index(SETTLE)
TOUCH_LENGTH = (CATCH + CYCLE) * TOUCH_FRAMES
SWAY_START = render_index(12)
SWAY_END = render_index(SINK_POSE + 9)
SINK_AT = render_index(SINK_POSE)
SIT_LENGTH = render_index(SINK_POSE + 104)
SEATED = render_index(SINK_POSE + 9)
RECOVER = SEATED + SIT_FPS


def landing_offset(index, stride=SETTLE):
    """The five directional loops share the same hand and foot phases."""
    slot = index if index < CATCH else CATCH + (index - CATCH) % CYCLE
    return slot * stride


def panic_index(tick, swing):
    """Keep the hands in phase even when the mouse changes direction."""
    if tick < CATCH:
        return max(0, tick)
    bank = min(BANKS - 1, max(0, floor((swing + 1) * (BANKS - 1) / 2 + 0.5)))
    return CATCH + bank * CYCLE + (tick - CATCH) % CYCLE


class DragStrikes:
    """Re-arm a held edge only after the pointer moves well back inside."""

    def __init__(self):
        self.edges = set()
        self.strikes = 0

    def move(self, before, target, dt, bounds, height):
        left, top, right, bottom = bounds
        x0, y0 = before
        x, y = target
        for edge, depth, closing in (
            ("left", left - x, x0 - x),
            ("right", x - right, x - x0),
            ("top", top - y, y0 - y),
            ("bottom", y - bottom, y - y0),
        ):
            if depth < -height * 0.13:
                self.edges.discard(edge)
            elif depth >= 0 and edge not in self.edges:
                self.edges.add(edge)
                # The standing anchor is lower than the all-poses carry bound.
                # Sliding sideways from the ground must not count as a fall.
                # closing - depth is the distance to this edge before the move.
                crossed = closing - depth > 1.0e-5
                if crossed and 0 < dt <= 0.20 and closing > max(1.0, 1.1 * height * dt):
                    self.strikes += 1


@dataclass(slots=True)
class Impacts:
    """Count distinct hard impacts only. Transport keeps all contacts separately."""

    scale: float
    count: int = 0

    def hit(self, speed, *, ground=False):
        if speed >= self.scale * (4.8 if ground else 0.65):
            self.count += 1

    @property
    def dizzy(self):
        return self.count >= 1


@dataclass(slots=True)
class Daze:
    """One episode, carried from the initial impact through the final landing.
    A second impact never resets the orbit, reaction phase or thought."""

    start: float
    caught: int
    phrase: str = ""
    from_x: float = 0
    to_x: float = 0
    direction: int = 1

    @property
    def fall_clip(self):
        return "situpL" if self.direction < 0 else "situp"

    def air_index(self, now, swing, ahead=0):
        t = max(0, now - self.start)
        # Carry forward the exact flail frame, then slow the cycle and gradually
        # let the torso follow the subsequent changes in direction more subtly.
        tick = self.caught + int(t * STUN_RATE + 1e-7) + ahead
        return panic_index(tick, swing * max(0.45, 1 - t / 0.28))

    def drift(self, elapsed):
        # Friction removes remaining lateral motion over the first few frames.
        t = min(1, max(0, elapsed * SIT_FPS / TOUCH_FRAMES))
        return self.from_x + (self.to_x - self.from_x) * (1 - (1 - t) ** 3)

    def phase(self, now):
        return max(0, int((now - self.start) * ORBIT_RATE + 1e-7))
