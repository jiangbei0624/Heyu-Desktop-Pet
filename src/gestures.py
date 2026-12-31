"""Position in screen pixels is sampled at OS event time. Every real tap is independent."""

from physics import ThrowSampler
from rebound import DEFAULT_REBOUND


class Gestures:
    def __init__(self):
        self.down = None
        self.dragging = False

    def press(self, x, y, clock, cx, foot, dpi):
        self.down = (x, y)
        self.offset = x - cx, y - foot
        self.threshold = max(4, 5 * dpi)
        self.dragging = False
        self.sampler = ThrowSampler()
        self.sampler.add(x, y, clock)

    def move(self, x, y, clock):
        if self.down is None:
            return
        self.sampler.add(x, y, clock)
        if not self.dragging:
            dx = x - self.down[0]
            dy = y - self.down[1]
            if dx * dx + dy * dy <= self.threshold**2:
                return
            self.dragging = True
        return (x - self.offset[0], y - self.offset[1])

    def release(self, clock, height, preset=DEFAULT_REBOUND):
        if self.down is None:
            return None
        self.down = None
        grab = self.dragging
        self.dragging = False
        return ("drop", self.sampler.velocity(clock, height, preset)) if grab else ("click", None)
