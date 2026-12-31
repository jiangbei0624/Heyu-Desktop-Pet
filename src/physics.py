"""Mouse-release estimation and ballistic desktop motion, in pixels and seconds.

Screen y increases downward. The caller supplies the allowed range for the
window origin, already adjusted for the window's transparent margins.
"""

from collections import deque
from dataclasses import dataclass
from math import copysign, hypot, inf, isfinite, sqrt

from reactions import Impacts
from rebound import DEFAULT_REBOUND, PROFILES, Response


def _scale(side):
    # A partial scaling keeps both thumbnail and large pets easy to throw.
    return sqrt(224.0 * max(1.0, side))


class ThrowSampler:
    """Use a new sampler per drag; feed press, moves and release in screen space."""

    def __init__(self):
        self._points = deque(maxlen=256)
        self._moved = -inf

    def add(self, x, y, t):
        if not all(map(isfinite, (x, y, t))):
            return
        points = self._points
        if points and t < points[-1][0]:
            return
        if points and (x, y) != points[-1][1:]:
            self._moved = t
        if points and t == points[-1][0]:
            points.pop()
        while points and t - points[0][0] > 0.110001:
            points.popleft()
        points.append((t, x, y))

    def velocity(self, t, side, preset=DEFAULT_REBOUND):
        """Return the release vector or (0, 0) for placement, jitter or a pause."""
        zero = (0.0, 0.0)
        pause = t - self._moved
        if not 0 <= pause < 0.080:
            return zero
        samples = [(s - t, x, y) for s, x, y in self._points if 0 <= t - s <= 0.110001]
        if len(samples) < 2 or samples[-1][0] - samples[0][0] < 0.006:
            return zero

        # A weighted line fit handles uneven event rates and coalesced messages.
        # Using times relative to release avoids subtracting large clock values.
        weights = [1.0 / (1 - 30 * s) for s, _, _ in samples]
        mid = sum(w * p[0] for w, p in zip(weights, samples)) / sum(weights)
        xx = xy = yy = 0.0
        _, end_x, end_y = samples[-1]
        for w, (s, x, y) in zip(weights, samples):
            a = w * (s - mid)
            xx += a * (s - mid)
            xy += a * (x - end_x)
            yy += a * (y - end_y)
        vx, vy = xy / xx, yy / xx
        speed = hypot(vx, vy)
        scale = _scale(side)
        if hypot(end_x - samples[0][1], end_y - samples[0][2]) < 0.045 * scale:
            return zero
        speed_out = min(speed, PROFILES[preset].max_speed * scale) * min(
            1.0, (0.080 - pause) / 0.055
        )
        if speed_out < 1.6 * scale:
            return zero
        return vx * speed_out / speed, vy * speed_out / speed


@dataclass(frozen=True, slots=True)
class Contact:
    edge: str
    time: float
    x: float
    y: float
    incoming: float
    outgoing: float


class Motion:
    """Ballistic flight evaluated at the exact next wall, ceiling or floor hit.
    All crossings within a delayed UI tick are resolved in chronological order.
    """

    def __init__(self, x, y, vx, vy, side, preset=DEFAULT_REBOUND):
        self.x, self.y, self.vx, self.vy = map(float, (x, y, vx, vy))
        self.heading = (1 if vx > 0 else -1) if abs(vx) > 32 else 0
        self.resting = False
        scale = _scale(side)
        self.impacts = Impacts(scale)
        self.response = Response(preset, hypot(vx, vy), scale, side)
        self.touchdown = False
        self.impact_vx = 0.0
        self.impact_tail = 0.0
        self._g = 9.9 * scale
        self._friction = 8.0 * scale
        self._min_slide = 0.085 * scale
        self._launched = False
        self.time = 0.0
        self.contacts = []
        self.total = 0

    def _record(self, edge, speed, outgoing):
        self.contacts.append(Contact(edge, self.time, self.x, self.y, speed, outgoing))
        self.total += 1

    def _side_time(self, left, right, friction):
        if not self.vx:
            return inf
        d = max(0.0, right - self.x if self.vx > 0 else self.x - left)
        v = abs(self.vx)
        if not friction:
            return d / v
        remaining = v * v - 2 * friction * d
        return inf if remaining < 0 else 2 * d / (v + sqrt(remaining))

    def _vertical_time(self, top, bottom):
        if self.vy < 0:
            d = max(0.0, self.y - top)
            at_top = self.vy * self.vy - 2 * self._g * d
            if at_top > 0:
                return 2 * d / (-self.vy + sqrt(at_top)), True
        d = max(0.0, bottom - self.y)
        speed = sqrt(self.vy * self.vy + 2 * self._g * d)
        if self.vy > 0:
            return 2 * d / (speed + self.vy), False
        return (speed - self.vy) / self._g, False

    def next_contact(self, bounds):
        """Seconds to the next boundary, for scheduling the contact frame."""
        if self.resting or not self._launched:
            return inf
        left, top, right, bottom = bounds
        grounded = self.y == bottom and self.vy == 0
        return min(
            self._side_time(left, right, self._friction if grounded else 0.0),
            inf if grounded else self._vertical_time(top, bottom)[0],
        )

    def _absorb(self, bottom, tail):
        self.touchdown = True
        self.impact_vx = self.vx
        self.impact_tail = tail
        self.y = bottom
        self.vx = self.vy = 0.0
        self.resting = True

    def step(self, dt, bounds, *, seat=False, struck=False):
        """Return edge names for existing callers. contacts preserves repeats."""
        left, top, right, bottom = bounds
        right, bottom = max(left, right), max(top, bottom)
        self.x = max(left, min(right, self.x))
        self.y = max(top, min(bottom, self.y))
        self.contacts.clear()
        if self.resting or dt <= 0 or not isfinite(dt):
            return set()
        if right == left:
            self.vx = 0.0
        if not self._launched:
            self.vx, self.vy = self.response.launch(self.vx, self.vy, bottom - self.y, self._g)
            self._launched = True
        if bottom == top:
            self.vy = 0.0
        profile = self.response.profile
        while dt > 0:
            grounded = self.y == bottom and self.vy == 0
            if grounded:
                if seat and (struck or self.impacts.dizzy):
                    self._absorb(bottom, dt)
                    break
                if not self.vx:
                    break

            friction = self._friction if grounded else 0.0
            side_time = self._side_time(left, right, friction)
            vertical_time, ceiling = (inf, False) if grounded else self._vertical_time(top, bottom)
            delta = min(side_time, vertical_time, dt)
            side = side_time <= delta
            vertical = vertical_time <= delta
            going_right = self.vx > 0
            if grounded:
                t = min(delta, abs(self.vx) / friction)
                slowing = copysign(friction, self.vx)
                self.x += t * (self.vx - 0.5 * slowing * t)
                self.vx = 0.0 if abs(self.vx) <= friction * delta else self.vx - slowing * t
            else:
                self.x += self.vx * delta
                self.y += delta * (self.vy + 0.5 * self._g * delta)
                self.vy += self._g * delta
            dt -= delta
            self.time += delta
            if side:
                self.x = right if going_right else left
                speed = abs(self.vx)
                self.impacts.hit(speed)
                self.vx = -self.vx * profile.wall
                self.heading = -1 if going_right else 1
                if abs(self.vx) < self._min_slide:
                    self.vx = 0.0
                self._record("right" if going_right else "left", speed, abs(self.vx))
            if vertical:
                speed = abs(self.vy)
                self.impacts.hit(speed, ground=not ceiling)
                if ceiling:
                    self.y = top
                    self.vy = profile.ceiling * speed
                    self.vx *= 0.985 if profile.flick else 0.95
                    self._record("top", speed, self.vy)
                else:
                    self.y = bottom
                    dazed = seat and (struck or self.impacts.dizzy)
                    lift, tangent = self.response.floor_speed(speed, self.vx, self._g, dazed)
                    self._record("bottom", speed, lift)
                    if dazed and not lift:
                        self._absorb(bottom, dt)
                        break
                    self.vy = -lift
                    self.vx = 0.0 if abs(tangent) < self._min_slide else tangent
        self.x = max(left, min(right, self.x))
        self.y = max(top, min(bottom, self.y))
        self.resting = self.y == bottom and self.vy == self.vx == 0
        return {hit.edge for hit in self.contacts}
