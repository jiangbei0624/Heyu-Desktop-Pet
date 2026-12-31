"""Animation, foot trajectories and pointer response. No Tk, disk or image objects."""

from dataclasses import dataclass, replace
from math import ceil, exp, tanh
from random import Random

from dialogue import Dialogue
from dreams import Dream, wake_route
from framing import plan, touch_edge
from habits import Bag, Routine
from physics import Motion
from reactions import (
    SETTLE,
    TOUCH_FRAMES,
    Daze,
    DragStrikes,
    landing_offset,
    panic_index,
)
from rebound import DEFAULT_REBOUND
from settings import DEFAULT_SLEEP, clamp


@dataclass(frozen=True, slots=True)
class Frame:
    key: str
    index: int


@dataclass(frozen=True, slots=True)
class Travel:
    origin: float
    gain: float

    def at(self, cell):
        return self.origin + self.gain * cell.travel


def route(clip, x, layout):
    """Use each original root sample. A step never flips its face or hands.
    Short desktops shrink the horizontal travel, not the playback speed.
    """
    s = layout.scale
    l, _, r, _ = layout.idle
    if clip.kind == "step":
        space = x - l if clip.distance < 0 else r - x
        return Travel(x, max(0, min(s, space / abs(clip.distance))))
    if clip.kind != "chase":
        return Travel(x, 0)
    # Find the maximum travel scale which keeps the butterfly AND the character visible.
    # The reach changes after the last footfall as the butterfly flies away.
    forward = clip.distance > 0
    space = layout.right - x if forward else x - layout.left
    gain = s
    for cell in clip.cells:
        if cell.travel * clip.distance <= 0 or abs(cell.travel) < 1:
            continue
        ahead = cell.right if forward else -cell.left
        gain = min(gain, (space - s * ahead) / abs(cell.travel))
    # Very narrow screens may not even have room for the wing span. Retain a
    # little movement there, keeping the actor itself in the work area.
    fallback = min(s, 0.40 * max(0, r - x if forward else x - l) / abs(clip.distance))
    return Travel(x, max(gain, fallback))


class Player:
    def __init__(self, lib, layout, now, rng=None):
        self.library = lib
        self.layout = layout
        self.rng = rng if rng is not None else Random()
        self.bag = Bag(lib.pool, self.rng)
        self.x, self.y = layout.home()
        self.flight = None
        self.rebound = DEFAULT_REBOUND
        self.dragging = False
        self.swing = 0.0
        self.frame = Frame("idle", 0)
        self.lifted_at = now
        self.landing = None
        self.drag_hits = DragStrikes()
        self.daze = None
        self.thoughts = Bag(getattr(lib, "thoughts", ()), self.rng)
        self.dialogue = Dialogue(getattr(lib, "dialogue", {}), self.rng)
        self.sleep_tick = 0
        self.dream = None
        self.wake_prefix = ()
        self.wake_clip = None
        self.last_drag = self.last_tick = now
        self.events = ()
        self.queued = None
        self.dirty = False
        self.routine = Routine(lib, self.rng, now)
        self.wake_pending = False
        self.after_wake = None
        self.blend_start = None
        self.framing = {}
        self.set_clip("idle", now)

    @property
    def key(self):
        return self.frame.key

    @property
    def action(self):
        return self.library.alias.get(self.key, self.key)

    @property
    def current(self):
        if self.wake_clip and self.key == "wake":
            return self.wake_clip
        return self.library[self.key]

    @property
    def in_bed(self):
        return self.current.loop_from is not None

    @property
    def asleep(self):
        return self.in_bed and self.frame.index >= self.current.loop_from

    @property
    def in_sleep_sequence(self):
        return self.in_bed or self.key == "wake"

    @property
    def roam_due(self):
        return self.routine.step_due

    @roam_due.setter
    def roam_due(self, value):
        self.routine.step_due = value

    def visual_at(self, ahead=0):
        """Keep logical actions separate from the actual frames in the clip bank."""
        i = self.frame.index + ahead
        c = self.current
        if self.key == "carry":
            if self.daze:
                return Frame("stunned", self.daze.air_index(self.last_tick, self.swing, ahead))
            if "panic" not in self.library:
                return self.frame
            tick = max(0, int((self.last_tick - self.lifted_at) * self.library["panic"].fps + 1e-7))
            return Frame("panic", panic_index(tick + ahead, self.swing))
        if self.landing is not None:
            if self.key == "situp" and i < TOUCH_FRAMES:
                return Frame("seatin", self.landing + i)
            if self.key == "land" and i < SETTLE:
                return Frame("settle", self.landing + i)
        if self.key == "wake" and self.wake_prefix:
            if i < len(self.wake_prefix):
                return Frame("turnrise", self.wake_prefix[i])
            i -= len(self.wake_prefix)
            c = self.library["wake"]
        if self.blend_start and self.key == "wake":
            blend, first = self.blend_start
            if i < blend.length:
                return Frame(blend.key, first + i)
        if c.loop_from is not None:
            if self.dream:
                turn = self.dream.turn_at(self.sleep_tick + ahead - c.loop_from)
                if turn is not None:
                    return Frame("turn", turn)
            return Frame(self.key, c.wrap(i))
        if i >= len(c.cells):
            # Preload recovery or the user's queued gesture before the last
            # frame. Very short external clips may be shorter than our prefetch.
            target = self.following()
            return Frame(target, self.library[target].wrap(i - len(c.cells)))
        if self.key == "situp" and self.daze:
            return Frame(self.daze.fall_clip, i)
        return Frame(self.key, i)

    @property
    def cell(self):
        visual = self.visual_at()
        return self.library[visual.key].cells[visual.index]

    @property
    def offset(self):
        track = self.framing.get(self.key)
        if not track:
            return 0.0, 0.0
        index = self.frame.index
        if self.key == "wake":
            index = max(0, index - len(self.wake_prefix))
        return track[index]

    @property
    def actor(self):
        dx, dy = self.offset
        if self.in_sleep_sequence:
            return self.x + dx, self.y + dy
        return self.x + dx + self.cell.actor * self.layout.scale, self.y

    @property
    def airborne(self):
        return self.flight is not None

    def set_clip(self, key, now):
        self.start = now
        self.last_tick = now
        candidates = [key]
        if key in self.library.variants:
            candidates.append(self.library.variants[key])
        paths = {k: route(self.library[k], self.x, self.layout) for k in candidates}
        best = max(v.gain for v in paths.values())
        key = (
            self.rng.choice([k for k in candidates if paths[k].gain >= best - 0.0001])
            if len(candidates) > 1
            else key
        )
        self.path = paths[key]
        clip = self.library[key]
        previous = self.current
        self.landing = None
        if key in ("land", "situp") and self.key == "carry" and "settle" in self.library:
            stride = TOUCH_FRAMES if key == "situp" else SETTLE
            self.landing = landing_offset(self.visual_at().index, stride)
        if key != "situp":
            self.daze = None
        waking = self.in_bed and key == previous.after
        origin = self.visual_at() if waking else None
        self.wake_clip = None
        self.wake_prefix = ()
        self.blend_start = None
        if waking and origin.key == "turn":
            # Prepend the nearest turn-to-side transition. Keep the original
            # 81 wake frames intact, including the motion of the pillow.
            self.wake_prefix = wake_route(origin.index)
            bank = self.library["turnrise"]
            extra = tuple(bank.cells[i] for i in self.wake_prefix)
            self.wake_clip = replace(clip, cells=extra + clip.cells)
        elif waking and previous.wake_blend:
            blend = previous.wake_blend
            phase = max(0, self.frame.index - previous.loop_from)
            self.blend_start = (blend, blend.first(phase, len(previous.cells) - previous.loop_from))
        self.sleep_tick = 0
        self.dream = (
            Dream(self.rng)
            if clip.loop_from is not None and "turn" in self.library and "turnrise" in self.library
            else None
        )
        self.wake_pending = False
        if key != "wake":
            self.after_wake = None
        if key != previous.after or key not in self.framing:
            self.framing = plan(self.library, key, self.layout, self.path, self.y)
        self.frame = Frame(key, 0)
        self.dialogue.enter(self.action)
        self.routine.started(clip)
        if key == "idle":
            self.routine.rested(previous, now)

    def switch_layout(self, layout, now, keep_floor=True):
        on_floor = abs(self.y - self.layout.floor) < 3
        self.layout = layout
        if on_floor and keep_floor:
            self.y = layout.floor
        if self.airborne:
            self.x, self.y = self._clamp_drag(self.x, self.y)
            self.flight.x, self.flight.y = self.x, self.y
        else:
            self.x, self.y = layout.clamp(self.x, self.y, self.dragging)
            if self.current.kind in ("step", "chase"):
                # Rebase at this exact frame, so resizing never restarts the walk.
                remaining = abs(self.current.distance - self.cell.travel)
                l, _, r, _ = layout.idle
                room = r - self.x if self.current.distance > 0 else self.x - l
                gain = min(layout.scale, max(0, room) / max(0.01, remaining))
                self.path = Travel(self.x - self.cell.travel * gain, gain)
            else:
                self.path = Travel(self.x, 0)
            if self.daze and self.key == "situp":
                self.x = self._stagger_x(self.x)
                self.daze.from_x = self.daze.to_x = self.x
            self.framing = plan(self.library, self.key, layout, self.path, self.y)
        self.dirty = True

    @property
    def motion_bounds(self):
        return self.layout.pillow if self.asleep else self.layout.motion

    def _clamp_drag(self, x, y):
        l, t, r, b = self.motion_bounds
        return clamp(l, r, x), clamp(t, b, y)

    def _reframe(self):
        # A change of monitor, a drag or a recall can move the bed to an edge.
        self.path = Travel(self.x, 0)
        self.framing = plan(self.library, self.key, self.layout, self.path, self.y)

    def home(self, now):
        self.x, self.y = self.layout.home()
        self.flight = self.queued = None
        self.dragging = False
        if self.in_sleep_sequence:
            self._reframe()
        else:
            self.routine.touch(now)
            self.set_clip("idle", now)
        self.dirty = True

    def valid_steps(self):
        l, _, r, _ = self.layout.idle
        return tuple(
            k
            for k in self.library.steps
            if l <= self.x + self.layout.scale * self.library[k].distance <= r
        )

    def pick(self):
        valid = self.valid_steps()
        return self.bag.draw(self.action, set(self.library.steps) - set(valid))

    def play(self, key, now):
        """An explicit menu selection. Never cut the pillow out from under her."""
        if key not in self.library:
            raise KeyError(key)
        self.routine.touch(now)
        if self.in_bed:
            if key == self.key:
                return
            self.request_wake(now, key if self.library[key].exposed else None)
            return
        if self.key == "wake":
            if self.library[key].exposed:
                self.after_wake = key
            return
        self._start(key, now)

    def request_wake(self, now, following=None):
        if not self.in_bed:
            return
        self.routine.touch(now)
        self.after_wake = following
        if not self.asleep or self.airborne or self.dragging:
            self.wake_pending = True
            return
        self.set_clip(self.current.after, now)
        self.dirty = True

    def _start(self, key, now):
        if (self.airborne or self.key == "situp") and self.library[key].exposed:
            # Finish the fall and stand up before starting a new upright pose.
            self.queued = key
            return
        self.x, self.y = self.layout.clamp(*self.actor)
        self.flight = self.queued = None
        self.dragging = False
        self.set_clip(key, now)
        self.dirty = True

    def tap(self, now):
        self.routine.touch(now)
        if self.in_sleep_sequence:
            if self.in_bed:
                self.request_wake(now)
            return "wake"
        key = self.pick()
        self.play(key, now)
        return key

    def stroll(self, now):
        keys = self.valid_steps()
        if not keys:
            self.roam_due = now + 10
            return
        # Occasionally continue in the previous direction; mostly turn back.
        choices = [k for k in keys if k != self.routine.last_step]
        k = self.rng.choice(choices if choices and self.rng.random() < 0.58 else keys)
        self._start(k, now)

    def _carry(self):
        if self.in_sleep_sequence:
            return
        self.framing = {}
        self.wake_prefix = ()
        self.wake_clip = None
        self.frame = Frame("carry", max(0, min(32, round(16 + self.swing * 16))))

    def _strike(self, now):
        if self.daze or self.in_sleep_sequence or "situp" not in self.library:
            return
        tick = max(0, int((now - self.lifted_at) * self.library["panic"].fps + 1e-7))
        self.daze = Daze(now, tick)

    def drag(self, x, y, now, *, bounce=True):
        if not self.dragging:
            if not self.in_sleep_sequence:
                self.dialogue.enter("panic")
            self.drag_hits = DragStrikes()
            if not self.airborne:
                self.lifted_at = now
            self.daze = None
        if self.in_sleep_sequence:
            self.framing = {}
        elif bounce:
            self.drag_hits.move(
                (self.x, self.y),
                (x, y),
                now - (self.last_drag if self.dragging else self.last_tick),
                self.motion_bounds,
                self.layout.height,
            )
            if self.drag_hits.strikes:
                self._strike(now)
        x, y = self._clamp_drag(x, y)
        self.flight = self.queued = None
        dt = now - self.last_drag
        if not self.dragging or dt < 0.0001 or dt > 0.14:
            self.swing = 0.0
        else:
            target = tanh((x - self.x) / dt / (self.layout.height * 3.1))
            self.swing += (target - self.swing) * (1 - exp(-dt * 18))
        self.dragging = True
        self.events = ()
        self.x, self.y = x, y
        self.last_drag = self.last_tick = now
        self._carry()

    @property
    def throw_preset(self):
        # Keep the pillow gentle, including a wake-up after an airborne click.
        return "soft" if self.in_sleep_sequence else self.rebound

    def drop(self, vx, vy, now, bounce):
        self.routine.touch(now)
        if not self.dragging and not self.airborne:
            self.lifted_at = now
            self.drag_hits = DragStrikes()
        self.dragging = False
        self.flight = self.queued = None
        self.last_tick = now
        self.events = ()
        if bounce:
            self.x, self.y = self._clamp_drag(self.x, self.y)
            self.flight = Motion(self.x, self.y, vx, vy, self.layout.height, self.throw_preset)
            self._carry()
        else:
            self.x, self.y = self.layout.clamp(self.x, self.y)
            self._land(now)

    def _stagger_x(self, target):
        # Use one envelope for the entire stagger, including the extended
        # wings and recovery. A frame-by-frame nudge would slide the foot.
        layout = self.layout
        l, _, r, _ = layout.for_bounds(self.library.extents[self.daze.fall_clip])
        return clamp(max(l, layout.idle[0]), min(r, layout.idle[2]), target)

    def _land(self, now, hit=None):
        if self.in_sleep_sequence:
            self._reframe()
            if self.wake_pending and self.asleep:
                self.request_wake(now, self.after_wake)
        elif hit and self.daze:
            # Use the last rebound, not the original throw. For a vertical
            # drop, favour the larger open side of the monitor.
            inward = 1 if self.x <= (self.layout.left + self.layout.right) / 2 else -1
            vx = hit.impact_vx
            direction = (1 if vx > 0 else -1) if abs(vx) > 30 else hit.heading or inward
            self.daze.direction = direction
            self.daze.from_x = self.x
            limit = self.layout.height * 0.18
            dx = clamp(-limit, limit, vx * 0.053)
            self.daze.to_x = self._stagger_x(self.x + dx)
            self.daze.phrase = self.thoughts.draw()
            self.set_clip("situp", now)
        else:
            self.set_clip("land", now)
        self.dirty = True

    def pause_for(self, secs):
        secs = max(0.0, secs)
        self.start += secs
        self.last_tick += secs
        self.last_drag += secs
        self.lifted_at += secs
        if self.daze:
            self.daze.start += secs
        self.routine.pause(secs)

    def advance(self, now, roam=True, *, tricks=True, sleep_minutes=DEFAULT_SLEEP):
        dt = max(0, now - self.last_tick)
        self.last_tick = now
        self.events = ()
        if (self.airborne or self.dragging) and self.in_sleep_sequence:
            # Pause the pose while physically moving the entire cushion.
            tick = self.sleep_tick if self.in_bed else self.frame.index
            self.start = now - tick / self.current.fps
        if self.dragging:
            if now - self.last_drag > 0.045:
                self.swing *= exp(-dt * 12)
                self._carry()
            return self.frame
        if self.flight is not None:
            ball = self.flight
            react = not self.in_sleep_sequence and "situp" in self.library
            ball.step(min(dt, 1.25), self.motion_bounds, seat=react, struck=self.daze is not None)
            self.events = tuple(c.edge for c in ball.contacts)
            if react and ball.impacts.dizzy:
                self._strike(now)
            self.x, self.y = ball.x, ball.y
            goal = tanh(ball.vx / (self.layout.height * 3.65))
            self.swing += (goal - self.swing) * (1 - exp(-dt * 15))
            self._carry()
            if ball.resting:
                self.flight = None
                self.y = self.layout.floor
                self.x, self.y = self.layout.clamp(self.x, self.y)
                self._land(now, ball if ball.touchdown else None)
            return self.frame
        if self.key == "idle":
            event = self.routine.next_event(now, roam, tricks, sleep_minutes)
            if event == ":step":
                self.stroll(now)
            elif event is not None:
                self._start(event, now)
        clip = self.current
        elapsed = max(0, now - self.start)
        if self.key == "idle":
            elapsed %= clip.duration
        i = clip.index(elapsed)
        if clip.kind in ("step", "chase"):
            self.x, self.y = self.layout.clamp(self.path.at(clip.cells[i]), self.y)
        elif clip.key == "situp" and self.daze:
            self.x, self.y = self.layout.clamp(self.daze.drift(elapsed), self.y)
        self.frame = Frame(clip.key, i)
        if self.in_bed:
            self.sleep_tick = int(elapsed * clip.fps + 1e-7)
            if self.wake_pending and self.asleep:
                self.request_wake(now, self.after_wake)
            return self.frame
        if self.key != "idle" and elapsed + 1.0e-8 >= clip.duration:
            dest = self.following()
            self.queued = None
            self.set_clip(dest, now)
            self.dirty = True
        return self.frame

    def following(self):
        if self.key in ("land", "situp") and self.queued:
            return self.queued
        if self.key == "wake" and self.after_wake:
            return self.after_wake
        return self.current.after or "idle"

    def next_ms(self, now):
        if self.airborne:
            lead = self.flight.next_contact(self.motion_bounds) - (now - self.last_tick)
            return max(1, ceil(lead * 1000)) if lead < 0.011 else 11
        if self.dragging:
            return 11
        fps = self.current.fps
        f = max(0, now - self.start) * fps
        if self.key == "situp":
            # Use the last presented frame as the deadline reference. If
            # composition crossed a frame boundary, present the due frame
            # promptly instead of sleeping through it for another 16 ms.
            return max(1, ceil(1000 * (self.frame.index + 1 - f) / fps - 1e-7))
        return max(2, round(1000 * (1 - f % 1) / fps))


def screen_rect(player):
    """Place the trimmed window. Only adjust *visible* bounds, never a transparent corner."""
    cell = player.cell
    g = player.layout
    s = g.scale
    width, height = round(cell.w * s), round(cell.h * s)
    origin = cell.left
    dx, dy = player.offset
    x = round(player.x + dx + origin * s)
    y = round(player.y + dy + cell.top * s)
    edge = round(2 * s)
    if player.current.subject_right and cell.right > player.current.subject_right:
        # Let an object fly off the desk, instead of dragging the actor after it.
        x = max(g.left - edge, x)
        width = max(1, min(width, g.right + edge - x))
    else:
        x = clamp(g.left - edge, g.right - width + edge, x)
    y = clamp(g.top - edge, g.floor - height + edge, y)
    if player.key == "carry" and player.airborne:
        l, t, r, b = player.motion_bounds
        hit = player.events
        x = touch_edge(
            x,
            g.left - edge,
            g.right - width + edge,
            player.x,
            l,
            r,
            0.42 * g.height,
            "left" in hit,
            "right" in hit,
        )
        y = touch_edge(
            y,
            g.top - edge,
            g.floor - height + edge,
            player.y,
            t,
            b,
            0.34 * g.height,
            "top" in hit,
            "bottom" in hit,
        )
    return round(x), round(y), width, height
