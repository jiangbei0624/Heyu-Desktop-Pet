"""Desk behaviour, driven only by time and direct interaction with Heyu."""

from math import inf


class Bag:
    """Use a shuffled deck, keeping unavailable directions for later."""

    def __init__(self, pool, rng):
        self.pool = tuple(pool)
        self.rng = rng
        self.todo = []
        self.last = None

    def draw(self, avoid=None, blocked=()):
        if not self.todo:
            self.todo = list(self.pool)
            self.rng.shuffle(self.todo)
        for exclusions in (
            set(blocked) | {self.last, avoid},
            {self.last, avoid},
            set(blocked) | {self.last},
            {self.last},
            set(),
        ):
            for i, key in enumerate(self.todo):
                if key not in exclusions:
                    self.last = self.todo.pop(i)
                    return self.last
        raise ValueError("动作池为空")


class Routine:
    """Independent timers for user inactivity, stationary gestures and side steps.

    Only explicit interaction updates the sleep deadline. Activity is scheduled
    from the end of animations, always leaving a quiet beat before another one.
    """

    def __init__(self, library, rng, now):
        self.library = library
        self.rng = rng
        self.last_touch = now
        self.poses = Bag(
            [
                key
                for key in library.pool
                if library[key].kind == "pose" and library[key].loop_from is None
            ],
            rng,
        )
        self.pose_due = now + rng.uniform(16, 23)
        self.step_due = now + rng.uniform(5.5, 9)
        self.last_action = None
        self.peek = None
        self.last_step = None

    def touch(self, now):
        self.last_touch = now

    def pause(self, dt):
        self.last_touch += dt
        self.pose_due += dt
        self.step_due += dt

    def started(self, clip):
        if clip.exposed:
            self.last_action = clip.key
        if clip.kind == "step":
            self.last_step = clip.key

    def rested(self, previous, now):
        if previous.key == "idle":
            return
        if previous.key == "wake":
            self.pose_due = now + self.rng.uniform(16, 23)
            self.step_due = now + self.rng.uniform(9, 16)
            return
        if previous.kind == "step":
            self.step_due = now + self.rng.uniform(16, 32)
        else:
            self.step_due = max(self.step_due, now + self.rng.uniform(5.5, 9))
        self.pose_due = max(self.pose_due, now + self.rng.uniform(6, 10))

    def available_time(self, now, minutes):
        return self.last_touch + 60 * minutes - now if minutes and "sleep" in self.library else inf

    def next_event(self, now, roam, tricks, minutes):
        """Wait out the last seconds before sleep instead of interrupting a gesture."""
        remaining = self.available_time(now, minutes)
        if remaining <= 0:
            return "sleep"
        step = self.step_due if roam else inf
        pose = self.pose_due if tricks and self.poses.pool else inf
        if min(step, pose) > now:
            return None
        if step <= pose:
            if remaining < 6.5:
                return None
            return ":step"
        if self.peek is None:
            self.peek = self.poses.draw(self.last_action)
        c = self.library[self.peek]
        duration = c.duration + (self.library[c.after].duration if c.after else 0)
        if duration + 1 > remaining:
            return None
        key = self.peek
        self.peek = None
        self.pose_due = now + duration + self.rng.uniform(23, 39)
        return key
