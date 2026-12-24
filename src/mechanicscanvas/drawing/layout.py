"""Where everything in the picture goes (plain geometry, no Qt).

Screen coordinates: x to the right, y down. The layout starts from the pulleys, because a
rope has to touch them, and works outwards along each slope, floor or hanging rope.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from mechanicscanvas.domain.problem import Place, Problem, climb, group
from mechanicscanvas.domain.values import is_letter
from mechanicscanvas.formatting import number as shown_number

BLOCK_LENGTH, BLOCK_HEIGHT = 66.0, 48.0
HANGING_WIDTH = 60.0
PULLEY_RADIUS = 14.0
#: Two blocks hanging from one pulley need a wide one to pass each other.
WIDE_PULLEY = 50.0
LEAD = 104.0  # rope between a pulley and the nearest block
GAP = 84.0  # rope between two blocks
WALL_ROPE, WALL_SPRING = 84.0, 120.0
_RIM = 12.0  # clear space between a table and a block hanging beside it

#: Blocks that move up and down, and are drawn upright.
_UPRIGHT = (Place.HANGING, Place.WALL)

type Point = tuple[float, float]


@dataclass(frozen=True, slots=True)
class BlockSpot:
    centre: Point
    #: Unit vectors on screen: forwards along the motion, and out of the surface.
    forward: Point
    out: Point
    #: Degrees to turn the block (clockwise on screen).
    turn: float
    width: float
    height: float

    @property
    def half(self) -> float:
        """Half the block's length along its line of motion."""
        return self.height / 2 if self.width == HANGING_WIDTH else self.width / 2

    def at(self, distance: float) -> Point:
        return along(self.centre, self.forward, distance)


@dataclass(frozen=True, slots=True)
class PulleySpot:
    centre: Point
    radius: float
    #: Where the rope arrives and where it leaves.
    enter: Point
    leave: Point
    #: What holds it: the end of its bracket.
    bracket: Point


@dataclass(frozen=True, slots=True)
class Ground:
    """A solid: its outline, and the edge (or edges) that things stand on."""

    outline: tuple[Point, ...]
    top: tuple[Point, ...]


@dataclass(frozen=True, slots=True)
class AngleMark:
    corner: Point
    #: Degrees anticlockwise from the x axis, as Qt draws arcs.
    start: float
    sweep: float
    text: str


@dataclass(frozen=True, slots=True)
class Layout:
    blocks: tuple[BlockSpot, ...]
    pulleys: tuple[PulleySpot, ...]
    grounds: tuple[Ground, ...]
    angles: tuple[AngleMark, ...]
    #: Where a rope or spring is fixed, and the direction from there into the wall.
    anchor: Point | None
    anchor_into: Point | None
    #: How far the picture may slide the blocks to either side.
    travel: float


def along(start: Point, direction: Point, distance: float) -> Point:
    return start[0] + direction[0] * distance, start[1] + direction[1] * distance


def _cross(one: Point, way_one: Point, two: Point, way_two: Point) -> Point:
    """Where two lines meet."""
    area = way_one[0] * way_two[1] - way_one[1] * way_two[0]
    distance = ((two[0] - one[0]) * way_two[1] - (two[1] - one[1]) * way_two[0]) / area
    return along(one, way_one, distance)


@dataclass(frozen=True, slots=True)
class _Side:
    """The blocks on one side of a pulley, all on one line."""

    members: tuple[int, ...]
    place: Place
    forward: Point
    out: Point
    rising: bool
    turn: float

    @property
    def half(self) -> float:
        return (BLOCK_HEIGHT if self.place in _UPRIGHT else BLOCK_LENGTH) / 2


def _side(problem: Problem, members: list[int]) -> _Side:
    first = members[0]
    angle = math.radians(climb(problem, first))
    place = problem.blocks[first].place
    return _Side(
        tuple(members),
        place,
        (math.cos(angle), -math.sin(angle)),
        (-math.sin(angle), -math.cos(angle)),
        climb(problem, first) >= 0,
        0.0 if place in _UPRIGHT else -math.degrees(angle),
    )


def arrange(problem: Problem) -> Layout:
    count = len(problem.blocks)
    sides = [
        _side(problem, [i for i in range(count) if group(problem, i) == number])
        for number in range(sum(problem.pulleys) + 1)
    ]
    spots: dict[int, BlockSpot] = {}

    def place(side: _Side, index: int, rope_point: Point) -> None:
        width = HANGING_WIDTH if side.place in _UPRIGHT else BLOCK_LENGTH
        spots[index] = BlockSpot(rope_point, side.forward, side.out, side.turn, width, BLOCK_HEIGHT)

    def gap_before(index: int) -> float:
        """Clear space between a block and the one before it."""
        return 0.0 if problem.joints[index - 1] == "touch" else GAP

    def backwards_from(side: _Side, point: Point, lead: float) -> None:
        distance = lead + side.half
        for index in reversed(side.members):
            place(side, index, along(point, side.forward, -distance))
            distance += 2 * side.half + (gap_before(index) if index else 0.0)

    def forwards_from(side: _Side, point: Point, lead: float) -> None:
        distance = lead + side.half
        for index in side.members:
            place(side, index, along(point, side.forward, distance))
            distance += 2 * side.half + (gap_before(index + 1) if index + 1 < count else 0.0)

    tie = problem.tie
    wall_gap = WALL_SPRING if tie is not None and tie.is_spring else WALL_ROPE
    pulleys: list[tuple[Point, float]] = []
    if len(sides) == 1:
        if problem.start is not None:
            forwards_from(sides[0], (0.0, 0.0), wall_gap)
        else:
            backwards_from(sides[0], (0.0, 0.0), wall_gap)
    else:
        left, right = sides[0], sides[-1]
        both_hang = left.place is Place.HANGING and right.place is Place.HANGING
        radius = WIDE_PULLEY if both_hang and len(sides) == 2 else PULLEY_RADIUS
        pulleys.append(((0.0, 0.0), radius))
        backwards_from(left, along((0.0, 0.0), left.out, radius), LEAD)
        far = (0.0, 0.0)
        if len(sides) == 3:
            middle = sides[1]
            number = len(middle.members)
            length = 2 * LEAD + number * BLOCK_LENGTH
            length += sum(gap_before(index) for index in middle.members[1:])
            forwards_from(middle, (0.0, -radius), LEAD)
            far = (length, 0.0)
            pulleys.append((far, radius))
        forwards_from(right, along(far, right.out, radius), LEAD)

    anchor = into = None
    if problem.start is not None:
        first = spots[0]
        anchor = along(first.centre, first.forward, -(first.half + wall_gap))
        into = (-first.forward[0], -first.forward[1])
    elif problem.end is not None:
        last = spots[count - 1]
        anchor = along(last.centre, last.forward, last.half + wall_gap)
        into = last.forward

    ordered = tuple(spots[index] for index in range(count))
    grounds, brackets = _grounds(sides, ordered, pulleys, anchor)
    return Layout(
        ordered,
        tuple(
            PulleySpot(
                centre,
                radius,
                along(centre, sides[number].out, radius),
                along(centre, sides[number + 1].out, radius),
                brackets[number],
            )
            for number, (centre, radius) in enumerate(pulleys)
        ),
        tuple(grounds),
        tuple(_angles(problem, sides, grounds)),
        anchor,
        into,
        40.0,
    )


def _foot(side: _Side, spot: BlockSpot) -> Point:
    """The point of the surface right under a block."""
    return along(spot.centre, side.out, -BLOCK_HEIGHT / 2)


def _grounds(
    sides: list[_Side],
    spots: tuple[BlockSpot, ...],
    pulleys: list[tuple[Point, float]],
    anchor: Point | None,
) -> tuple[list[Ground], list[Point]]:
    """Solids under the blocks, and where each pulley's bracket is fixed."""
    solid = [side for side in sides if side.place not in _UPRIGHT]
    brackets = [(centre[0], centre[1] - radius - 34.0) for centre, radius in pulleys]
    if not solid:
        return [], brackets
    lowest = max(spot.centre[1] + BLOCK_HEIGHT / 2 for spot in spots)
    if any(side.place is Place.HANGING for side in sides):
        lowest += 70.0  # room to move down
    margin = 74.0
    top: list[Point] = []
    for number, side in enumerate(sides):
        if side.place is Place.HANGING:
            continue
        first, last = _foot(side, spots[side.members[0]]), _foot(side, spots[side.members[-1]])
        # Left end: beside a hanging block, where the last surface ended, or in the open.
        if number and sides[number - 1].place is Place.HANGING:
            centre, radius = pulleys[number - 1]
            edge = centre[0] - radius + HANGING_WIDTH / 2 + _RIM
            top.append(_cross(first, side.forward, (edge, 0.0), (0.0, 1.0)))
            brackets[number - 1] = top[-1]
        elif number:
            before = sides[number - 1]
            corner = _cross(
                _foot(before, spots[before.members[-1]]), before.forward, first, side.forward
            )
            top.append(corner)
            brackets[number - 1] = corner
        else:
            back = side.half + margin
            if anchor is not None and _is_behind(anchor, spots[0], side):
                back = math.dist(anchor, spots[side.members[0]].centre)
            top.append(along(first, side.forward, -back))
        if number == len(sides) - 1:
            ahead = side.half + margin
            if anchor is not None and not _is_behind(anchor, spots[-1], side):
                ahead = math.dist(anchor, spots[side.members[-1]].centre)
            top.append(along(last, side.forward, ahead))
        elif sides[number + 1].place is Place.HANGING:
            centre, radius = pulleys[number]
            edge = centre[0] + radius - HANGING_WIDTH / 2 - _RIM
            top.append(_cross(last, side.forward, (edge, 0.0), (0.0, 1.0)))
            brackets[number] = top[-1]
    lowest = max(lowest, *(point[1] for point in top))
    if all(side.place is Place.FLOOR for side in sides):
        lowest = top[0][1] + 18.0
    outline = (*top, (top[-1][0], lowest), (top[0][0], lowest))
    return [Ground(outline, tuple(top))], brackets


def _is_behind(anchor: Point, spot: BlockSpot, side: _Side) -> bool:
    return (anchor[0] - spot.centre[0]) * side.forward[0] + (
        anchor[1] - spot.centre[1]
    ) * side.forward[1] < 0


def _angles(problem: Problem, sides: list[_Side], grounds: list[Ground]) -> list[AngleMark]:
    marks = []
    for number, side in enumerate(sides):
        if side.place is not Place.SLOPE:
            continue
        angle = problem.blocks[side.members[0]].angle
        top = grounds[0].top
        # The low end of the slope is where its angle is usually marked.
        corner = top[0] if side.rising else top[-1]
        if not side.rising and number < len(sides) - 1:
            continue
        marks.append(
            AngleMark(
                corner,
                0.0 if side.rising else 180.0,
                angle if side.rising else -angle,
                shown_number(angle, 4) + ("" if is_letter(angle) else "°"),
            )
        )
    return marks


def rope_ends(
    layout: Layout, link: int, shift: tuple[float, ...]
) -> tuple[Point | None, Point | None]:
    """Where the rope (or spring) before block ``link`` runs, with blocks moved."""
    count = len(layout.blocks)
    if link == 0:
        begin = layout.anchor
    else:
        spot = layout.blocks[link - 1]
        begin = along(spot.at(shift[link - 1]), spot.forward, spot.half)
    if link == count:
        end = layout.anchor
    else:
        spot = layout.blocks[link]
        end = along(spot.at(shift[link]), spot.forward, -spot.half)
    return begin, end
