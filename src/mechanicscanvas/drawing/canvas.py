"""A small SVG canvas: shapes, arrows, and labels that keep out of one another's way.

Only plain attributes are used (no style sheets or web-only features), so the same text can be
shown by a browser, by Qt and in a printed page.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from html import escape

type Point = tuple[float, float]

FONT = "Arial, Helvetica, 'Liberation Sans', sans-serif"
INK = "#000000"
MUTED = "#5a5a5a"
LINE = "#808080"
SOLID = "#d8d8d8"
PAPER = "#ffffff"
BLOCK = "#fff3c4"
ROPE = "#5a3a00"
CHOSEN = "#000080"
MOTION = "#c04000"
#: One colour per kind of force, the same in every picture, diagram and table.
FORCE_COLOURS = {
    "weight": "#006000",
    "normal": "#0000c0",
    "friction": "#c00000",
    "drag": "#a03060",
    "tension": "#8a5a00",
    "push": "#8a5a00",
    "spring": "#006a6a",
    "applied": "#900090",
}

# Widths of Arial's characters in thousandths of the size; anything else counts as a digit.
_WIDE = {
    **dict.fromkeys("ijl'|", 222),
    **dict.fromkeys(" .,:;!/ft()[]I", 278),
    **dict.fromkeys("r-", 333),
    **dict.fromkeys("ckJsvxyz", 500),
    **dict.fromkeys("FTZ", 611),
    **dict.fromkeys("ABEKPSVXY", 667),
    **dict.fromkeys("CDHNRUw", 722),
    **dict.fromkeys("GOQ", 778),
    **dict.fromkeys("mM", 833),
    **dict.fromkeys("+=<>~−≤≥≈", 584),
    "W": 944,
    "%": 889,
    "°": 400,
    "₀": 370,
    "₁": 370,
    "₂": 370,
    "₃": 370,
    "²": 333,
}
_SUBSCRIPT = re.compile(r"(?<=\w)_(\w+)")
#: Ready-made small digits are too small in some fonts, so they are drawn as real subscripts.
_SMALL = re.compile(r"(?<=\w)([₀-₉]+)")
_DIGITS = str.maketrans("₀₁₂₃₄₅₆₇₈₉", "0123456789")


def text_width(text: str, size: float, *, bold: bool = False) -> float:
    wide = sum(_WIDE.get(letter, 556) for letter in text)
    return wide * size / 1000 * (1.06 if bold else 1.0)


@dataclass(frozen=True, slots=True)
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h

    def overlap(self, other: Box) -> float:
        w = min(self.right, other.right) - max(self.x, other.x)
        h = min(self.bottom, other.bottom) - max(self.y, other.y)
        return w * h if w > 0 and h > 0 else 0.0

    def holds(self, other: Box) -> bool:
        return (
            self.x <= other.x
            and self.y <= other.y
            and self.right >= other.right
            and self.bottom >= other.bottom
        )

    def grown(self, by: float) -> Box:
        return Box(self.x - by, self.y - by, self.w + 2 * by, self.h + 2 * by)

    def joined(self, other: Box) -> Box:
        x, y = min(self.x, other.x), min(self.y, other.y)
        return Box(x, y, max(self.right, other.right) - x, max(self.bottom, other.bottom) - y)


def around(points: Iterable[Point], margin: float = 0.0) -> Box:
    listed = list(points)
    xs, ys = [p[0] for p in listed], [p[1] for p in listed]
    return Box(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)).grown(margin)


def along(start: Point, way: Point, distance: float) -> Point:
    return start[0] + way[0] * distance, start[1] + way[1] * distance


def dots(start: Point, end: Point, wide: float = 4.0) -> list[Box]:
    """Small boxes along a line, for labels to keep away from."""
    steps = max(1, int(math.dist(start, end) / 10))
    return [
        Box(
            start[0] + (end[0] - start[0]) * n / steps - wide,
            start[1] + (end[1] - start[1]) * n / steps - wide,
            2 * wide,
            2 * wide,
        )
        for n in range(steps + 1)
    ]


def _n(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


@dataclass(slots=True)
class Canvas:
    parts: list[str] = field(default_factory=list)
    extent: Box | None = None

    def _cover(self, box: Box) -> None:
        self.extent = box if self.extent is None else self.extent.joined(box)

    def raw(self, text: str) -> None:
        self.parts.append(text)

    def open(self, group: str, **data: object) -> None:
        """Start a group that an interface can find: ``<g class="force" data-kind="friction">``."""
        extra = "".join(f' data-{key}="{escape(str(value))}"' for key, value in data.items())
        self.parts.append(f'<g class="{group}"{extra}>')

    def close(self) -> None:
        self.parts.append("</g>")

    # ----- Shapes -----------------------------------------------------------------------

    def line(
        self, a: Point, b: Point, colour: str = INK, width: float = 2.0, *, dash: str = ""
    ) -> None:
        self.path([a, b], colour, width, dash=dash)

    def path(
        self,
        points: Sequence[Point],
        colour: str = INK,
        width: float = 2.0,
        *,
        fill: str = "none",
        closed: bool = False,
        dash: str = "",
    ) -> None:
        d = "M" + " L".join(f"{_n(x)} {_n(y)}" for x, y in points) + (" Z" if closed else "")
        self.curve(d, colour, width, fill=fill, dash=dash)
        self._cover(around(points, width / 2))

    def curve(
        self,
        d: str,
        colour: str = INK,
        width: float = 2.0,
        *,
        fill: str = "none",
        dash: str = "",
        covers: Box | None = None,
    ) -> None:
        dashes = f' stroke-dasharray="{dash}"' if dash else ""
        edge = "none" if not width else colour
        self.parts.append(
            f'<path d="{d}" fill="{fill}" stroke="{edge}" stroke-width="{_n(width)}" '
            f'stroke-linejoin="round" stroke-linecap="round"{dashes}/>'
        )
        if covers is not None:
            self._cover(covers)

    def circle(
        self, centre: Point, radius: float, colour: str = INK, width: float = 2.0, fill: str = PAPER
    ) -> None:
        edge = colour if width else "none"
        self.parts.append(
            f'<circle cx="{_n(centre[0])}" cy="{_n(centre[1])}" r="{_n(radius)}" fill="{fill}" '
            f'stroke="{edge}" stroke-width="{_n(width)}"/>'
        )
        self._cover(around([centre], radius + width / 2))

    def rect(
        self,
        centre: Point,
        width: float,
        height: float,
        *,
        turn: float = 0.0,
        colour: str = INK,
        edge: float = 2.0,
        fill: str = BLOCK,
    ) -> list[Point]:
        corners = corners_of(centre, width, height, turn)
        self.path(corners, colour, edge, fill=fill, closed=True)
        return corners

    def solid(self, outline: Sequence[Point]) -> None:
        self.path(outline, LINE, 1.0, fill=SOLID, closed=True)

    def hatched(self, point: Point, into: Point, half: float) -> None:
        """A wall seen from the side, square to whatever is fixed to it."""
        side = (-into[1], into[0])
        steps = max(3, int(half * 2 / 9))
        for n in range(steps + 1):
            start = along(point, side, -half + n * 2 * half / steps)
            self.line(start, along(along(start, into, 9), side, 6), MUTED, 1.2)
        self.line(along(point, side, -half), along(point, side, half), INK, 3.0)

    def spring(self, start: Point, end: Point, coils: int = 9, wide: float = 9.0) -> None:
        length = math.dist(start, end) or 1.0
        way = ((end[0] - start[0]) / length, (end[1] - start[1]) / length)
        side = (-way[1], way[0])
        lead = min(12.0, length * 0.15)
        points = [start, along(start, way, lead)]
        span = length - 2 * lead
        for n in range(2 * coils):
            middle = along(start, way, lead + span * (n + 0.5) / (2 * coils))
            points.append(along(middle, side, wide if n % 2 == 0 else -wide))
        points += [along(end, way, -lead), end]
        self.path(points, FORCE_COLOURS["spring"], 2.2)

    def arrow(
        self, start: Point, tip: Point, colour: str, width: float = 2.8, *, dash: str = ""
    ) -> None:
        length = math.dist(start, tip) or 1.0
        way = ((tip[0] - start[0]) / length, (tip[1] - start[1]) / length)
        head = min(12.0, length * 0.6)
        self.line(start, along(tip, way, -head * 0.8), colour, width, dash=dash)
        back = along(tip, way, -head)
        side = (-way[1], way[0])
        self.path(
            [tip, along(back, side, head * 0.45), along(back, side, -head * 0.45)],
            colour,
            0,
            fill=colour,
            closed=True,
        )

    # ----- Text -------------------------------------------------------------------------

    def text(
        self,
        text: str,
        at: Point,
        size: float = 14.0,
        colour: str = INK,
        *,
        bold: bool = False,
        anchor: str = "middle",
        turn: float = 0.0,
        backing: bool = False,
    ) -> None:
        """Text centred on ``at`` (or starting or ending there). ``f_A`` gets a real subscript."""
        pieces = _pieces(text, size, bold)
        whole = sum(width for *_, width in pieces)
        x = at[0] - (whole / 2 if anchor == "middle" else whole if anchor == "end" else 0.0)
        base = at[1] + size * 0.36
        weight = ' font-weight="bold"' if bold else ""
        rotate = f' transform="rotate({_n(turn)} {_n(at[0])} {_n(at[1])})"' if turn else ""
        box = Box(x, at[1] - size * 0.62, whole, size * 1.3)
        if backing:
            self.parts.append(
                f'<rect x="{_n(box.x - 2)}" y="{_n(box.y)}" width="{_n(box.w + 4)}" '
                f'height="{_n(box.h)}" fill="{PAPER}" fill-opacity="0.82"/>'
            )
        for piece, height, drop, width in pieces:
            # Not every renderer keeps a space at the start of a text element.
            bare = piece.lstrip()
            lead = text_width(piece[: len(piece) - len(bare)], height, bold=bold)
            self.parts.append(
                f'<text x="{_n(x + lead)}" y="{_n(base + drop)}" font-family="{FONT}" font-size="{_n(height)}"'
                f'{weight} fill="{colour}"{rotate}>{escape(bare)}</text>'
            )
            x += width
        self._cover(box if not turn else around([at], max(box.w, box.h) / 2))

    def svg(self, view: Box | None = None, *, title: str = "") -> str:
        box = view or self.extent or Box(0, 0, 10, 10)
        name = f"<title>{escape(title)}</title>" if title else ""
        role = f' role="img" aria-label="{escape(title)}"' if title else ""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{_n(box.x)} {_n(box.y)} {_n(box.w)} '
            f'{_n(box.h)}" width="{_n(box.w)}" height="{_n(box.h)}"{role}>{name}{"".join(self.parts)}</svg>'
        )


def corners_of(centre: Point, width: float, height: float, turn: float = 0.0) -> list[Point]:
    angle = math.radians(turn)
    cos, sin = math.cos(angle), math.sin(angle)
    return [
        (centre[0] + x * cos - y * sin, centre[1] + x * sin + y * cos)
        for x, y in (
            (-width / 2, -height / 2),
            (width / 2, -height / 2),
            (width / 2, height / 2),
            (-width / 2, height / 2),
        )
    ]


def _pieces(text: str, size: float, bold: bool) -> list[tuple[str, float, float, float]]:
    """Plain and subscript runs, each with its size, how far it drops and its width."""
    text = _SMALL.sub(lambda match: f"_{match[1].translate(_DIGITS)}", text)
    found = []
    place = 0
    for match in _SUBSCRIPT.finditer(text):
        found.append((text[place : match.start()], size, 0.0))
        found.append((match[1], size * 0.72, size * 0.22))
        place = match.end()
    found.append((text[place:], size, 0.0))
    pieces = []
    for piece, height, drop in found:
        if piece:
            pieces.append((piece, height, drop, text_width(piece, height, bold=bold)))
    return pieces


def label_size(text: str, size: float, *, bold: bool = True) -> tuple[float, float]:
    return sum(width for *_, width in _pieces(text, size, bold)) + 4, size * 1.3


def place_label(
    tip: Point,
    way: Point,
    size: tuple[float, float],
    taken: Sequence[Box],
    inside: Box | None = None,
) -> Box:
    """A spot by the tip of an arrow that covers nothing already there, if there is one."""
    w, h = size
    side = (-way[1], way[0])
    first = (
        tip[0] + way[0] * 5 + (way[0] - 1) * w / 2,
        tip[1] + way[1] * 5 + (way[1] - 1) * h / 2,
    )
    best, least = Box(first[0], first[1], w, h), math.inf
    # Beyond the tip first; if there is no room, back along the arrow at its side.
    for outward in (*range(7), *range(-1, -12, -1)):
        for sideways in (0, 1, -1, 2, -2, 3, -3):
            step = sideways * (10.0 + abs(side[0]) * w * 0.28)
            spot = Box(
                first[0] + way[0] * outward * 12.0 + side[0] * step,
                first[1] + way[1] * outward * 12.0 + side[1] * step,
                w,
                h,
            )
            cost = sum(spot.overlap(other) for other in taken)
            if inside is not None and not inside.holds(spot):
                cost += 1e6
            if cost == 0:
                return spot
            if cost < least:
                best, least = spot, cost
    return best
