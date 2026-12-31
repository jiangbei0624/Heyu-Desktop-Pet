"""Immutable motion data. The player never imports code from an action pack."""

import io
import json
import re
import struct
from dataclasses import dataclass, replace
from pathlib import Path

from PIL import Image

import animation_pages
from dialogue import load_cues
from dreams import PERIOD, RISE_LENGTH
from reactions import (
    ORBIT_PERIOD,
    ORBIT_RATE,
    PANIC_LENGTH,
    POSE_RATE,
    SETTLE_LENGTH,
    SIT_FPS,
    SIT_LENGTH,
    STUN_RATE,
    TOUCH_LENGTH,
)


@dataclass(frozen=True, slots=True)
class Cell:
    offset: int
    length: int
    left: float
    top: float
    w: int
    h: int
    travel: float
    actor: float
    crown: float = 0.0
    page: animation_pages.Page | None = None

    @property
    def right(self):
        return self.left + self.w

    @property
    def bottom(self):
        return self.top + self.h


@dataclass(frozen=True, slots=True)
class WakeBlend:
    key: str
    stride: int
    length: int

    def first(self, phase, period):
        """Return the pre-rendered transition closest to the current breath."""
        return ((phase + self.stride // 2) % period // self.stride) * self.length


@dataclass(frozen=True, slots=True)
class Clip:
    key: str
    title: str
    kind: str
    fps: int
    cells: tuple
    path: Path
    preview: int = 0
    after: str = ""
    exposed: bool = False
    # Let detached effects travel beyond the subject at the screen edge.
    subject_right: float | None = None
    # The intro plays once. The tail repeats until an explicit request plays 'after'.
    loop_from: int | None = None
    wake_blend: WakeBlend | None = None

    def wrap(self, i):
        if self.loop_from is None:
            return min(i, len(self.cells) - 1)
        if i < self.loop_from:
            return i
        return self.loop_from + (i - self.loop_from) % (len(self.cells) - self.loop_from)

    def index(self, seconds):
        return self.wrap(max(0, int(seconds * self.fps + 1e-7)))

    @property
    def duration(self):
        return len(self.cells) / self.fps

    @property
    def distance(self):
        return self.cells[-1].travel

    def read(self, i):
        cell = self.cells[i]
        if cell.page is not None:
            return animation_pages.read(self.path, cell)
        with self.path.open("rb") as f:
            f.seek(cell.offset)
            data = f.read(cell.length)
        with Image.open(io.BytesIO(data), formats=["WEBP"]) as im:
            if im.size != (cell.w, cell.h):
                raise ValueError("动画尺寸异常：" + self.key)
            return im.convert("RGBA")


def _number(value, lo, hi, integral=True):
    if type(value) not in ((int,) if integral else (int, float)) or not lo <= value <= hi:
        raise ValueError("动作参数超出范围")
    return value


def load(folder, spec, public=True, external=False):
    key = spec["key"]
    if not isinstance(key, str) or not re.fullmatch(r"[\w-]{1,40}", key):
        raise ValueError("动作标识无效")
    title = spec.get("title", key)
    if not isinstance(title, str) or not title or len(title) > 18:
        raise ValueError("动作名称无效")
    kind = spec.get("kind", "pose") if public else "support"
    if kind not in (("pose",) if external else ("pose", "step", "chase", "support")):
        raise ValueError(kind)
    path = (folder / (key + ".hya")).resolve()
    size = path.stat().st_size
    if path.parent != folder.resolve() or size > 128 * 1024 * 1024:
        raise ValueError("资源路径或大小无效")
    with path.open("rb") as f:
        signature = f.read(4)
        if signature != b"HY31" and (external or signature != b"HY32"):
            raise ValueError("动作文件版本无效")
        hsize = _number(struct.unpack("<I", f.read(4))[0], 1, 262144)
        raw = json.loads(f.read(hsize))
        off = f.tell()
    if (
        raw["key"] != key
        or not isinstance(raw["frames"], list)
        or len(raw["frames"]) != _number(raw["n"], 1, 2048)
    ):
        raise ValueError("帧清单不一致")
    fps = _number(raw["fps"], 1, 60)
    preview = _number(spec.get("preview", 0), 0, raw["n"] - 1)
    cells = []
    if signature == b"HY32":
        items = animation_pages.entries(raw["frames"], raw.get("groups"))
    else:
        items = ((r, None) for r in raw["frames"])
    for a, page in items:
        anchored = not external and key in ("stunned", "seatin", "situp", "situpL")
        if not isinstance(a, list) or len(a) != (8 if anchored else 7):
            raise ValueError("帧索引缺失")
        num, l, t, w, h, dx, cx = a[:7]
        crown = _number(a[7], -800, 800, False) if anchored else 0.0
        _number(num, 8, 8 * 1024 * 1024)
        _number(w, 1, 1600)
        _number(h, 1, 1600)
        for v in (l, t, cx):
            _number(v, -1600, 1600, False)
        _number(dx, -16000, 16000, False)
        if kind not in ("step", "chase") and dx != 0:
            raise ValueError("非移动动作含有位移")
        if kind in ("step", "chase") and not cells and abs(dx) > 0.01:
            raise ValueError("位移起点不在原点")
        cells.append(Cell(off, num, l, t, w, h, dx, cx, crown, page))
        if page is None or page.index == page.count - 1:
            off += num
    if off != size:
        raise ValueError("动作数据不完整：" + key)
    return Clip(
        key,
        title,
        kind,
        fps,
        tuple(cells),
        path,
        preview,
        spec.get("after", "") if not external else "",
        public,
        spec.get("subject_right") if not external else None,
        spec.get("loop_from") if not external else None,
        WakeBlend(**spec["wake_blend"]) if not external and "wake_blend" in spec else None,
    )


class Library(dict):
    def __init__(self, folder, extras=None):
        super().__init__()
        meta = json.loads((folder / "catalog.json").read_text("utf-8-sig"))
        self.height = meta["height"]
        self.rejected = []
        for entry in meta["actions"]:
            self[entry["key"]] = load(folder, entry)
        for key in meta["support"]:
            self[key] = load(folder, {"key": key}, False)
        self.variants = meta.get("variants", {})
        self.alias = {k: v for v, k in self.variants.items()}
        for primary, alternate in self.variants.items():
            alt = load(folder, {"key": alternate, "title": self[primary].title, "kind": "chase"})
            self[alternate] = replace(alt, exposed=False)
            main = self[primary]
            if (
                main.fps != alt.fps
                or len(main.cells) != len(alt.cells)
                or main.kind != "chase"
                or alt.distance * main.distance >= 0
            ):
                raise ValueError("追蝶方向或长度有误")
        for clip in self.values():
            if clip.after and (clip.after not in self or self[clip.after].exposed):
                raise ValueError("收尾动作缺失：" + clip.key)
            if clip.loop_from is not None:
                _number(clip.loop_from, 1, len(clip.cells) - 1)
                blend = clip.wake_blend
                if not clip.after or not blend or blend.key not in self:
                    raise ValueError("睡眠动作缺少唤醒片段")
                track = self[blend.key]
                n = len(clip.cells) - clip.loop_from
                if (
                    blend.stride < 1
                    or n % blend.stride
                    or not 0 < blend.length < len(self[clip.after].cells)
                    or len(track.cells) != n // blend.stride * blend.length
                    or track.exposed
                    or track.fps != self[clip.after].fps
                ):
                    raise ValueError("唤醒过渡与睡姿帧数不符")
        # These support clips contain indexed pose banks. Their shapes are part
        # of the playback protocol, unlike the length of an ordinary gesture.
        banks = {
            "turn": (2 * PERIOD, 24),
            "turnrise": (RISE_LENGTH, 24),
            "panic": (PANIC_LENGTH, 24),
            "settle": (SETTLE_LENGTH, POSE_RATE),
            "stunned": (PANIC_LENGTH, STUN_RATE),
            "orbit": (ORBIT_PERIOD, ORBIT_RATE),
            "seatin": (TOUCH_LENGTH, SIT_FPS),
            "situp": (SIT_LENGTH, SIT_FPS),
            "situpL": (SIT_LENGTH, SIT_FPS),
        }
        for key, shape in banks.items():
            if key in self and (
                (len(self[key].cells), self[key].fps) != shape or self[key].exposed
            ):
                raise ValueError("交互动作帧组错误：" + key)
        if "turnrise" in self and (
            "turn" not in self
            or "sleep" not in self
            or self["sleep"].fps != 24
            or self["wake"].fps != 24
            or len(self["sleep"].cells) - self["sleep"].loop_from != PERIOD
        ):
            raise ValueError("翻身与睡眠循环不匹配")
        if "settle" in self and (
            "panic" not in self or "land" not in self or self["land"].fps != 36
        ):
            raise ValueError("落地与提起动作不匹配")
        self.thoughts = ()
        if "situp" in self or "situpL" in self:
            if not {"stunned", "orbit", "seatin", "panic", "situp", "situpL"}.issubset(self):
                raise ValueError("碰撞动作片段不全")
            lines = json.loads((folder / "thoughts.json").read_text("utf-8-sig"))["situp"]
            if (
                not isinstance(lines, list)
                or not lines
                or any(not isinstance(v, str) or not 1 <= len(v.strip()) <= 14 for v in lines)
            ):
                raise ValueError("坐地气泡文字不符合要求")
            self.thoughts = tuple(dict.fromkeys(s.strip() for s in lines))
        if extras and extras.is_dir():
            for fn in sorted(extras.glob("*.json"))[:60]:
                try:
                    if fn.stat().st_size > 65536:
                        raise ValueError("清单过大")
                    spec = json.loads(fn.read_text("utf-8-sig"))
                    if spec["key"] != fn.stem or fn.stem in self or fn.stem in banks:
                        raise ValueError("动作名冲突")
                    clip = load(extras, spec, external=True)
                    clip.read(clip.preview)
                    self[clip.key] = clip
                except (
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                    struct.error,
                    Image.DecompressionBombError,
                ):
                    self.rejected.append(fn.name)
        self.dialogue = load_cues(folder, self)
        self.pool = tuple(k for k, v in self.items() if v.exposed)
        self.steps = tuple(k for k in self.pool if self[k].kind == "step")
        self.extents = {}
        for k, v in self.items():
            self.extents[k] = (
                min(c.left for c in v.cells),
                min(c.top for c in v.cells),
                max(c.right for c in v.cells),
                max(c.bottom for c in v.cells),
            )
