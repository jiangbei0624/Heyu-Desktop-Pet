"""Bounded frame cache and look-ahead decoder. Tk/Win32 work stays on the UI thread."""

from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from threading import Lock

from PIL import Image

import animation_pages
from dialogue_view import DialogueView
from engine import screen_rect
from impact_view import ImpactView

_EDGE = [0 if a < 5 else a for a in range(256)]


class Frames:
    def __init__(self, library, limit=39 * 1024 * 1024):
        self.library = library
        self.effects = ImpactView(library)
        self.bubbles = DialogueView(library)
        self.last_offset = (0, 0)
        self.limit = limit
        self.memory = 0
        self.cache = OrderedDict()
        self.lock = Lock()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="HeyuFrame")
        self.generation = None
        self.pending = {}
        self.last = self.last_xy = None

    def _decode(self, tag):
        f, w, h = tag
        im = self.library[f.key].read(f.index)
        # Resize premultiplied values to avoid pale edges over a dark desktop.
        if (w, h) != im.size:
            im = im.resize((w, h), Image.Resampling.BICUBIC)
        im.putalpha(im.getchannel("A").point(_EDGE))
        data = im.convert("RGBa").tobytes("raw", "BGRa")
        with self.lock:
            if tag not in self.cache:
                while self.cache and self.memory + len(data) > self.limit:
                    _, old = self.cache.popitem(last=False)
                    self.memory -= len(old)
                self.cache[tag] = data
                self.memory += len(data)
        return data

    def get(self, tag):
        with self.lock:
            if tag in self.cache:
                self.cache.move_to_end(tag)
                return self.cache[tag]
        future = self.pending.pop(tag, None)
        if future and not future.cancelled():
            return future.result()
        return self._decode(tag)

    def prepare(self, player):
        frame = player.frame
        scale = player.layout.scale
        gen = (frame.key, scale)
        if gen != self.generation:
            self.generation = gen
            for f in self.pending.values():
                f.cancel()
            self.pending.clear()
        self.pending = {k: v for k, v in self.pending.items() if not v.done()}
        for ahead in range(1, 7):
            visual = player.visual_at(ahead)
            c = self.library[visual.key].cells[visual.index]
            tag = (visual, round(c.w * scale), round(c.h * scale))
            with self.lock:
                if tag in self.cache or tag in self.pending:
                    continue
            if len(self.pending) >= 8:
                break
            self.pending[tag] = self.pool.submit(self._decode, tag)

    def show(self, player, layer):
        x, y, w, h = screen_rect(player)
        f = player.visual_at()
        stamps = self.effects.layers(player, (x, y, w, h))
        if not stamps:
            stamps = self.bubbles.layers(player, (x, y, w, h))
        tag = (f, w, h, tuple((item.key, item.x, item.y) for item in stamps))
        if tag == self.last:
            if (x, y) != self.last_xy:
                layer.move(x + self.last_offset[0], y + self.last_offset[1])
        else:
            raw_width = round(player.cell.w * player.layout.scale)
            data = self.get((f, raw_width, h))
            if raw_width > w:
                # Keep the same actor scale and trim only the outgoing pixels.
                stride = 4 * raw_width
                data = b"".join(data[y0 : y0 + 4 * w] for y0 in range(0, len(data), stride))
            self.last_offset = (0, 0)
            if stamps:
                data, w, h, ox, oy = self.effects.combine(data, w, h, stamps)
                self.last_offset = ox, oy
            layer.show(data, w, h, x + self.last_offset[0], y + self.last_offset[1])
            self.last = tag
            self.prepare(player)
        self.last_xy = (x, y)

    def invalidate(self):
        self.last = self.last_xy = None

    def close(self):
        self.pool.shutdown(wait=True, cancel_futures=True)
        self.pending.clear()
        self.cache.clear()
        animation_pages.clear()
        self.effects.clear()
        self.bubbles.clear()
        self.memory = 0
