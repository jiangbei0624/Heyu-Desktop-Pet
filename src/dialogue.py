"""Play one line at the chosen part of a gesture. No image or window dependencies."""

import json
from dataclasses import dataclass
from random import Random

from habits import Bag


@dataclass(frozen=True, slots=True)
class Cue:
    start: int
    end: int
    side: str
    lines: tuple


@dataclass(frozen=True, slots=True)
class Line:
    key: str
    words: str
    cue: Cue


def load_cues(folder, clips):
    path = folder / "dialogue.json"
    if not path.exists():
        return {}
    result = {}
    for action, spec in json.loads(path.read_text("utf-8-sig")).items():
        if action not in clips:
            continue
        clip = clips[action]
        cue = Cue(spec["start"], spec["end"], spec["side"], tuple(spec["lines"]))
        if not (
            type(cue.start) is int
            and type(cue.end) is int
            and 0 <= cue.start < cue.end <= (clip.loop_from or len(clip.cells))
            and cue.side in ("left", "right")
            and isinstance(spec["lines"], list)
            and cue.lines
            and all(
                isinstance(s, str) and 0 < len(s.strip()) <= 14 and s.isprintable()
                for s in cue.lines
            )
            and len(cue.lines) == len(set(cue.lines))
        ):
            raise ValueError("气泡台词或出现时间有误 " + action)
        result[action] = cue
    return result


class Dialogue:
    def __init__(self, cues, rng):
        # Independent draw order. Picking a phrase never advances the action,
        # sleep or butterfly RNG and drawing a frame has no side effects.
        local = Random()
        local.setstate(rng.getstate())
        self.decks = {key: Bag(cue.lines, local) for key, cue in cues.items()}
        self.cues = cues
        self.active = self.dream = None

    def choose(self, key):
        if key in self.decks:
            return Line(key, self.decks[key].draw(), self.cues[key])
        return None

    def enter(self, key):
        self.active = self.choose(key)
        self.dream = self.choose("turn") if key == "sleep" else None

    def visible(self, player):
        if player.daze or player.airborne:
            return None
        line = self.active
        i = player.frame.index
        if player.key == "carry":
            if not player.dragging or not line or line.key != "panic":
                return None
            i = int(
                max(0, player.last_tick - player.lifted_at) * player.library["panic"].fps + 1e-7
            )
        elif player.dragging:
            return None
        elif player.key == "sleep" and player.asleep:
            if not self.dream or not player.dream:
                return None
            # Only the first turn of this sleep can speak. Sustained sleep
            # and all subsequent roll cycles remain silent.
            line = self.dream
            i = player.sleep_tick - player.current.loop_from - player.dream.first
        elif not line or player.action != line.key:
            return None
        elif player.key == "wake":
            i -= len(player.wake_prefix)
        if not line or not line.cue.start <= i < line.cue.end:
            return None
        return line, i
