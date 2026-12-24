"""Force arrows on a body, with labels, drawn the same way everywhere."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from mechanicscanvas.formatting import final, number
from mechanicscanvas.solver.forces import Arrow

from .canvas import FORCE_COLOURS, Box, Canvas, Point, along, dots, label_size, place_label


@dataclass(frozen=True, slots=True)
class Drawn:
    """One arrow ready to draw: where it starts, where it ends and where its label belongs."""

    arrow: Arrow
    body: int
    start: Point
    tip: Point
    #: The label goes beyond the tip, or beside the arrow in this direction.
    beside: Point | None = None
    #: Shown instead of the size, such as "F = ?" for a force the question asks for.
    text: str = ""


def arrow_label(arrow: Arrow, *, letters: bool = False) -> str:
    if letters:
        return arrow.symbol
    if arrow.span is not None:
        low, high = sorted((abs(arrow.span[0]), abs(arrow.span[1])))
        if arrow.span[0] < 0 < arrow.span[1]:
            return f"{arrow.symbol} up to {final(high, 'N')}"
        return f"{arrow.symbol} = {number(low, 3)} to {final(high, 'N')}"
    return f"{arrow.symbol} = {final(arrow.size, 'N')}"


def draw_arrows(
    canvas: Canvas,
    drawn: Sequence[Drawn],
    taken: list[Box],
    *,
    letters: bool = False,
    size: float = 14.0,
    inside: Box | None = None,
) -> None:
    for item in drawn:
        taken += dots(item.start, item.tip)
    for item in drawn:
        colour = FORCE_COLOURS[item.arrow.kind]
        canvas.open("force", kind=item.arrow.kind, body=item.body)
        canvas.arrow(item.start, item.tip, colour)
        length = math.dist(item.start, item.tip) or 1.0
        way = ((item.tip[0] - item.start[0]) / length, (item.tip[1] - item.start[1]) / length)
        text = item.text or arrow_label(item.arrow, letters=letters)
        spot = place_label(
            item.tip if item.beside is None else along(item.start, way, length * 0.6),
            way if item.beside is None else item.beside,
            label_size(text, size),
            taken,
            inside,
        )
        taken.append(spot)
        canvas.text(
            text, (spot.x + spot.w / 2, spot.y + spot.h / 2), size, colour, bold=True, backing=True
        )
        canvas.close()


def shown(arrows: Sequence[Arrow]) -> list[Arrow]:
    """The arrows worth drawing: forces of no size are left out."""
    largest = max((arrow.size for arrow in arrows), default=0.0)
    return [a for a in arrows if a.size > 1e-9 * largest and a.size > 1e-12 or a.span is not None]


def way_of(arrow: Arrow, otherwise: Point = (0.0, -1.0)) -> Point:
    """Its direction on screen, where y points down."""
    if arrow.size <= 1e-12:
        return otherwise
    return arrow.x / arrow.size, -arrow.y / arrow.size


def edge_distance(width: float, height: float, turn: float, way: Point) -> float:
    """Distance from the centre of a turned box to its edge in this direction."""
    angle = math.radians(turn)
    x = abs(way[0] * math.cos(angle) + way[1] * math.sin(angle))
    y = abs(-way[0] * math.sin(angle) + way[1] * math.cos(angle))
    return min(
        width / 2 / x if x > 1e-9 else math.inf,
        height / 2 / y if y > 1e-9 else math.inf,
    )
