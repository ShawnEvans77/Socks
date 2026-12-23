"""Everyone's sock, the same one frontend/src/Sock.tsx gives them, in text.

A character cell holds two pixels, one over the other: "▀" is the top one in the
text color, over the bottom one in the background color.
"""

from __future__ import annotations

from functools import lru_cache

from rich.color import Color
from rich.style import Style
from rich.text import Text
from textual.widgets import Static

from .look import PAGE

WIDTH, ROWS = 17, 10
# A pixel's place in the 64 by 64 drawing. The leg's edges fall between two pixels.
_LEFT, _TOP, _SIZE = 11.5, 3, 2.75
_FINE = 4  # samples each way in a pixel, which makes the edges soft

Rgb = tuple[int, int, int]


def _rgb(color: str) -> Rgb:
    return tuple(int(color[at:at + 2], 16) for at in (1, 3, 5))


def _pale(color: str) -> str:
    """A pale yarn, a little softer in the dark."""
    return "#" + "".join(
        f"{round(light * 0.94 + dark * 0.06):02x}" for light, dark in zip(_rgb(color), _rgb("#341926")))


# Knit, trim and mark, in the order of YARNS in Sock.tsx, with its dark colors.
_YARNS = (
    ("#c73a68", "#f2b03a", _pale("#fbe3ea")),
    ("#f2b03a", "#c73a68", _pale("#fff6df")),
    ("#ec8fab", "#9c2a53", _pale("#fff1f4")),
    ("#3fa088", _pale("#f6c9a8"), _pale("#e3f2ea")),
    ("#9a7bd0", _pale("#f0a6b8"), _pale("#efe6f8")),
    ("#e46c45", "#f5cda8", _pale("#ffe9d6")),
    ("#5ca3d6", _pale("#f7e2b0"), _pale("#e8f3fb")),
)


# The patterns are drawn on the pixels themselves. Shrunk from the page they blur.
def _stripes(column: int, row: int) -> bool:
    return row % 4 < 2


def _dots(column: int, row: int) -> bool:
    return row % 3 == 1 and (column + row // 3 % 2 * 2) % 4 == 3


def _argyle(column: int, row: int) -> bool:
    return abs((column - 1) % 4 - 2) + abs(row % 5 - 2) < 2


def _zigzag(column: int, row: int) -> bool:
    return row % 4 == abs(column % 4 - 2)


_PATTERNS = (_stripes, _dots, _argyle, _zigzag)


def _curve(start, one, two, end, steps=16):
    for step in range(1, steps + 1):
        t = step / steps
        yield tuple(
            (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * d
            for a, b, c, d in zip(start, one, two, end)
        )


# SHAPE in Sock.tsx.
_OUTLINE = [
    (17, 6), (39, 6), (39, 30.5),
    *_curve((39, 30.5), (39, 33.9), (40.6, 36.1), (43.6, 37.6)), (51.2, 41.5),
    *_curve((51.2, 41.5), (59.8, 45.9), (57.4, 59), (47.2, 59)), (37, 59),
    *_curve((37, 59), (25, 59), (17, 51.5), (17, 40)),
]


def _inside(x: float, y: float) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(_OUTLINE, _OUTLINE[1:] + _OUTLINE[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def _seed(name: str) -> int:
    seed = 7
    for letter in name.strip().lower():
        seed = (seed * 31 + ord(letter)) & 0xFFFFFFFF
    return seed


def picked(name: str) -> tuple[int, int]:
    """Which yarn and pattern a name gets, as in Sock.tsx."""
    seed = _seed(name or "socks")
    return seed % len(_YARNS), (seed >> 4) % len(_PATTERNS)


@lru_cache(maxsize=64)
def _pixels(yarn: int, pattern: int) -> tuple[tuple[Rgb, ...], ...]:
    knit, trim, mark = (_rgb(color) for color in _YARNS[yarn])
    page, marked = _rgb(PAGE), _PATTERNS[pattern]

    def at(x: float, y: float, is_marked: bool) -> Rgb:
        if 14.25 <= x <= 41.75 and y <= 14:
            return trim
        if not _inside(x, y):
            return page
        if (x - 18) ** 2 + (y - 52) ** 2 < 12.5 ** 2 or (x - 57) ** 2 + (y - 52) ** 2 < 11.5 ** 2:
            return trim
        return mark if is_marked else knit

    def pixel(column: int, row: int) -> Rgb:
        samples = [
            at(_LEFT + (column + (i + 0.5) / _FINE) * _SIZE, _TOP + (row + (j + 0.5) / _FINE) * _SIZE,
               marked(column, row))
            for i in range(_FINE) for j in range(_FINE)
        ]
        return tuple(round(sum(part) / len(samples)) for part in zip(*samples))

    return tuple(tuple(pixel(column, row) for column in range(WIDTH)) for row in range(ROWS * 2))


def sock(name: str, rows: int = ROWS) -> Text:
    """The sock, or only its first ``rows`` rows while it is being knitted."""
    pixels = _pixels(*picked(name))
    text = Text(no_wrap=True, end="")
    for row in range(ROWS):
        if row:
            text.append("\n")
        for top, bottom in zip(pixels[row * 2], pixels[row * 2 + 1]):
            if row < rows:
                text.append("▀", Style(color=Color.from_rgb(*top), bgcolor=Color.from_rgb(*bottom)))
            else:
                text.append(" ")
    return text


class SockView(Static):
    """Someone's sock. ``knit`` makes it appear a row at a time, from the cuff down."""

    DEFAULT_CSS = f"SockView {{ width: {WIDTH}; height: {ROWS}; }}"

    def __init__(self, name: str = "", knit: bool = False):
        super().__init__(sock(name, 0 if knit else ROWS))
        self._person, self._knit, self._rows = name, knit, 0

    def on_mount(self) -> None:
        if self._knit and self.app.animation_level == "none":
            self.update(sock(self._person))
        elif self._knit:
            self._timer = self.set_interval(0.05, self._next_row)

    def _next_row(self) -> None:
        self._rows += 1
        self.update(sock(self._person, self._rows))
        if self._rows == ROWS:
            self._timer.stop()

    def show(self, name: str) -> None:
        if name != self._person:
            self._person = name
            self.update(sock(name))
