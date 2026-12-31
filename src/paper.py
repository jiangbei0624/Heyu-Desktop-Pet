"""The original control panel's DPI-scaled drawing primitives, shared by all sheets."""

PAPER = "#fcfaf6"
INK = "#282a38"
SOFT = "#676573"
RED = "#ad3635"
BLUSH = "#fbe5df"
HAIR = "#e2dcd3"


class Drawing:
    def n(self, x):
        return round(x * self.s)

    def rect(self, x, y, w, h, color, r=9):
        p = self.n
        a, b, c, d = p(x), p(y), p(x + w), p(y + h)
        r = p(min(r, w / 2, h / 2))
        return self.cv.create_polygon(
            [
                a + r,
                b,
                c - r,
                b,
                c,
                b,
                c,
                b + r,
                c,
                d - r,
                c,
                d,
                c - r,
                d,
                a + r,
                d,
                a,
                d,
                a,
                d - r,
                a,
                b + r,
                a,
                b,
            ],
            fill=color,
            smooth=True,
            splinesteps=14,
            outline="",
        )

    def text(self, x, y, string, size=13, color=INK, bold=False, anchor="center"):
        return self.cv.create_text(
            self.n(x),
            self.n(y),
            text=string,
            anchor=anchor,
            fill=color,
            font=("Microsoft YaHei UI", -max(9, self.n(size)), "bold" if bold else "normal"),
        )

    def line(self, x, y, end, color=HAIR):
        self.cv.create_line(self.n(x), self.n(y), self.n(end), self.n(y), fill=color)
