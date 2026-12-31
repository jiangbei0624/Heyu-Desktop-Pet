"""Per-throw response curves. The selector and solver share this one table."""

from dataclasses import dataclass
from math import copysign, sqrt


@dataclass(frozen=True, slots=True)
class Profile:
    label: str
    max_speed: float
    wall: float
    ceiling: float
    floor: float
    grip: float
    fade: float
    flick: float
    min_arc: float


DEFAULT_REBOUND = "chain"
PROFILES = {
    #             label   cap   side    top   floor  slide   tail   launch min height
    "soft": Profile("轻柔", 9.5, 0.58, 0.48, 0.445, 0.70, 0, 0, 0),
    "chain": Profile("连弹", 13.0, 0.92, 0.85, 0.805, 0.955, 0.052, 0.43, 0.088),
    "spring": Profile("高弹", 15.0, 0.965, 0.92, 0.885, 0.978, 0.033, 0.49, 0.066),
}


def level(x):
    t = min(1.0, max(0.0, x))
    return t * t * (3 - 2 * t)


class Response:
    """Pick a curve when released. Neither the frame rate nor the number of
    desktop redraws contributes to the energy loss."""

    def __init__(self, preset, speed, scale, size):
        self.profile = PROFILES[preset]
        self.scale = scale
        self.height = size
        self.power = level((speed / scale - 1.6) / 6.5) if self.profile.flick else 0.0
        self.floor_power = None
        self.returns = 0

    def launch(self, vx, vy, distance, g):
        # Redirect some of a fast sideways flick into a shallow arc near the
        # floor. Preserve speed and leave ordinary drags and drops unmodified.
        if not self.power or vy > abs(vx) * 0.16:
            return vx, vy
        normal = min(abs(vx) * self.profile.flick * self.power, 5.4 * self.scale)
        required = normal * normal - 2 * g * distance
        if required <= vy * vy:
            return vx, vy
        return copysign(sqrt(max(0, vx * vx + vy * vy - required)), vx), -sqrt(required)

    def floor_speed(self, normal, horizontal, gravity, dazed):
        """Return the upward and tangential speeds, or zero lift to settle."""
        profile = self.profile
        if self.floor_power is None:
            # A high free fall still rebounds. A quiet placement stays gentle.
            falling = 0.52 * level((normal / self.scale - 4.8) / 3.1)
            self.floor_power = max(self.power, falling) if profile.flick else 0.0
        weight = self.floor_power
        if weight <= 0.001:
            if dazed:
                return 0.0, horizontal
            upward = normal * 0.445
            return (upward if upward >= self.scale * 0.48 else 0.0), horizontal * 0.70
        # Keep the first few arcs tall. Absorb more on later landings so that
        # the last contact is definite, without a string of sub-pixel hops.
        n = self.returns
        strength = sqrt(weight)
        coefficient = 0.445 + (profile.floor - 0.445) * strength
        coefficient = max(0.35, coefficient - profile.fade * n * (0.7 + 0.18 * n))
        upward = normal * coefficient
        threshold = 2 * gravity * self.height * profile.min_arc
        if upward * upward < threshold:
            if dazed:
                return 0.0, horizontal
            return 0.0, horizontal * 0.70
        tangential = 0.70 + (profile.grip - 0.70) * strength
        tangential = max(0.48, tangential - 0.58 * profile.fade * n)
        self.returns += 1
        return upward, horizontal * tangential
