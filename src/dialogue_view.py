"""Independent, non-physical thought layer for ordinary and automatic actions."""

from functools import lru_cache

from impact_view import Sticker, _fade, smooth, thought
from PIL import Image
from settings import clamp


@lru_cache(maxsize=64)
def _tile(text, size, left, gain, opacity):
    original = thought(text, size, left)
    if gain != 100:
        original = original.resize(
            (round(original.width * gain / 100), round(original.height * gain / 100)),
            Image.Resampling.LANCZOS,
        )
    return _fade(original, opacity)


class DialogueView:
    def __init__(self, lib):
        self.lib = lib
        self.quote = None
        self.layout = None
        self.top = {}

    def clear(self):
        self.quote = self.layout = None
        _tile.cache_clear()

    def _high_point(self, clip, line):
        if clip.key not in self.top:
            # A single clearance for the entire reading interval avoids
            # hitching when a hand, a paper crane or a butterfly moves.
            window = clip.cells[line.cue.start : line.cue.end]
            self.top[clip.key] = min(a.top for a in window)
        return self.top[clip.key]

    def layers(self, player, rect):
        status = player.dialogue.visible(player)
        if status is None:
            return []
        line, i = status
        cue = line.cue
        key = player.key if line.key == "chase" else line.key
        clip = self.lib[key]
        gx, gy, bw, bh = rect
        g = player.layout
        s = g.scale
        px = max(13, round(s * 36))
        offset_x, offset_y = player.offset
        cx = player.x + offset_x + player.cell.actor * s
        high = player.y + offset_y + self._high_point(clip, line) * s
        if self.quote is not line or self.layout is not g:
            self.quote = line
            self.layout = g
            left = cue.side == "left"
            if key == "chaseL":
                left = not left
            width = thought(line.words, px, left).width
            space = width + 64 * s
            if (cx - g.left if left else g.right - cx) < space:
                left = cx > (g.left + g.right) / 2
            self.left = left
        left = self.left
        dt = (i - cue.start) / clip.fps
        tail = (cue.end - i) / clip.fps
        alpha = smooth(0, 0.15, dt) * smooth(0, 0.19, tail)
        if alpha < 0.03:
            return []
        size = round(
            100
            * (0.78 + 0.22 * alpha + 0.043 * smooth(0.06, 0.16, dt) * (1 - smooth(0.16, 0.30, dt)))
        )
        ident = (line.words, px, left, size, round(20 * alpha))
        im = _tile(*ident)
        if im.width > g.right - g.left:
            w = g.right - g.left
            im = im.resize((w, max(1, round(w * im.height / im.width))), Image.Resampling.LANCZOS)
        w, h = im.size
        dx = round(58 * s)
        x0 = cx - dx - w if left else cx + dx
        y0 = high + 13 * s - h + round((1 - alpha) * 9 * s)
        # With little space above the crest, keep a clear lane beside the
        # sprite. A drag down from the top never forces the actor to move.
        pad = max(2, round(6 * s))
        if y0 < g.top and gy - g.top < h:
            room_left = gx - g.left
            room_right = g.right - gx - bw
            if max(room_left, room_right) >= w + pad:
                put_left = left
                if (room_left if left else room_right) < w + pad:
                    put_left = not left
                if put_left != left:
                    ident = (line.words, px, put_left, size, round(20 * alpha))
                    im = _tile(*ident)
                x0 = gx - pad - w if put_left else gx + bw + pad
                y0 = max(g.top, gy + round(20 * s))
            elif gy + bh + pad + h <= g.floor:
                y0 = gy + bh + pad
            else:
                # Rare case of a very small work area. Keep the text visible.
                y0 = g.top
        x = round(clamp(g.left, g.right - w, x0))
        y = round(clamp(g.top, g.floor - h, y0))
        return [Sticker(("line", *ident, im.size), x - gx, y - gy, im)]
