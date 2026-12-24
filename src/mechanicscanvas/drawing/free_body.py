"""Free-body diagrams: one body on its own, with every force on it to one scale."""

from __future__ import annotations

import math

from mechanicscanvas.formatting import final
from mechanicscanvas.solver.forces import Arrow
from mechanicscanvas.study.solution import Body

from .arrows import Drawn, draw_arrows, shown, way_of
from .canvas import (
    BLOCK,
    CHOSEN,
    INK,
    LINE,
    MOTION,
    MUTED,
    Box,
    Canvas,
    Point,
    along,
    around,
    corners_of,
)

WIDTH, HEIGHT = 330.0, 330.0
_BLOCK = 32.0


def direction_words(x: float, y: float) -> str:
    """Which way an acceleration points, for the line under a diagram."""
    if abs(x) < 1e-9 * abs(y):
        return "upwards" if y > 0 else "downwards"
    if abs(y) < 1e-9 * abs(x):
        return "to the right" if x > 0 else "to the left"
    return f"{'up' if y > 0 else 'down'} and to the {'right' if x > 0 else 'left'}"


def free_body(
    body: Body, *, letters: bool = False, forces: bool = True, note: bool = True, index: int = 0
) -> str:
    """One diagram as SVG. Without ``forces`` it is an empty one to draw on."""
    canvas = Canvas()
    frame = Box(0, 0, WIDTH, HEIGHT)
    title = f"{body.name}: {body.caption}" if body.caption else body.name
    canvas.text(title, (10, 16), 15, CHOSEN, bold=True, anchor="start")
    centre = (WIDTH / 2, HEIGHT / 2 - 2)
    reach = 104.0
    arrows = shown(body.arrows)
    largest = max((a.size for a in arrows), default=1.0) or 1.0

    tilt = body.tilt
    if tilt is not None:
        # The two directions used in the working: along the surface and square to it.
        angle = math.radians(tilt)
        for x, y in ((math.cos(angle), -math.sin(angle)), (math.sin(angle), math.cos(angle))):
            canvas.line(
                along(centre, (x, y), -reach * 1.08),
                along(centre, (x, y), reach * 1.08),
                LINE,
                1.0,
                dash="2 4",
            )
    turn = 0.0 if tilt is None else -tilt
    point = body.shape == "point"
    side = 10.0 if point else _BLOCK
    taken = [Box(0, 0, 150, 30), around(corners_of(centre, side, side, turn))]
    if forces:
        slanted = tilt is not None and 1e-9 < abs(tilt) % 90 < 90 - 1e-9
        weight = next((a for a in arrows if a.kind == "weight"), None)
        if slanted and weight is not None:
            _weight_parts(canvas, centre, tilt or 0.0, weight.size, reach / largest)
        draw_arrows(
            canvas,
            _spread(arrows, centre, reach / largest, index, along_surface(body)),
            taken,
            letters=letters,
            inside=Box(4, 28, WIDTH - 8, HEIGHT - 60),
        )
    if point:
        canvas.circle(centre, 5, INK, 0, INK)
    else:
        canvas.rect(centre, side, side, turn=turn, fill=BLOCK, edge=1.8)
    if note and forces:
        _note(canvas, body, letters=letters)
    return canvas.svg(frame, title=f"Free-body diagram of {body.name}")


def _weight_parts(canvas: Canvas, centre: Point, tilt: float, size: float, scale: float) -> None:
    """The weight split along and across the slope, as the working uses it."""
    angle = math.radians(tilt)
    down = max(34.0, size * scale)
    forward = (math.cos(angle), -math.sin(angle))
    inwards = (math.sin(angle), math.cos(angle))
    canvas.open("parts")
    for way, length in ((forward, -down * math.sin(angle)), (inwards, down * math.cos(angle))):
        if abs(length) > 14:
            canvas.arrow(centre, along(centre, way, length), "#70a070", 1.4, dash="4 3")
    canvas.close()


def along_surface(body: Body) -> Point:
    """Up its surface on screen: for a friction force that may point either way."""
    if body.tilt is None:
        return 0.0, -1.0
    angle = math.radians(body.tilt)
    side = -1.0 if angle < 0 else 1.0
    return side * math.cos(angle), -side * math.sin(angle)


def _spread(
    arrows: list[Arrow], centre: Point, scale: float, index: int, surface: Point
) -> list[Drawn]:
    """Arrows from the middle; those in the same direction side by side."""
    groups: dict[tuple[int, int], list[Arrow]] = {}
    for arrow in arrows:
        way = way_of(arrow, surface)
        groups.setdefault((round(way[0] * 50), round(way[1] * 50)), []).append(arrow)
    drawn = []
    for alike in groups.values():
        for place, arrow in enumerate(alike):
            way = way_of(arrow, surface)
            offset = 13.0 * (place - (len(alike) - 1) / 2)
            start = along(centre, (-way[1], way[0]), offset)
            length = max(34.0, arrow.size * scale)
            drawn.append(Drawn(arrow, index, start, along(start, way, length)))
    return drawn


def _note(canvas: Canvas, body: Body, *, letters: bool) -> None:
    x, y = body.acceleration
    size = math.hypot(x, y)
    if size <= 1e-9:
        text, colour = "ΣF = 0: the forces balance", MUTED
    elif body.shape == "point" and not body.caption:
        text, colour = f"Resultant R = {final(size * (body.mass or 1.0), 'N')}", MOTION
    elif letters or body.mass is None:
        text, colour = f"ΣF = m a, {direction_words(x, y)}", MOTION
    else:
        total = final(body.mass * size, "N")
        text, colour = f"ΣF = m a = {total} {direction_words(x, y)}", MOTION
    canvas.text(text, (WIDTH / 2, HEIGHT - 14), 13, colour, bold=True)
