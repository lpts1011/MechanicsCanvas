"""A force problem: blocks in a row, joined by ropes, rods or contact, perhaps tied to a wall.

Blocks are listed from left to right. Going along the row is "forwards"; every block can only
move forwards or backwards along its own surface, or up and down if it hangs or slides on a
wall. Other situations (lifts, stacked blocks, ropes at angles, movable pulleys) are in
``special.py``.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass, field
from enum import StrEnum

from .values import is_letter

MAX_BLOCKS = 6
DEFAULT_G = 9.8


class ProblemError(ValueError):
    """The problem cannot be set up or solved; the message says what to change."""


class Place(StrEnum):
    FLOOR = "floor"
    SLOPE = "slope"
    HANGING = "hanging"
    WALL = "wall"


#: Directions a force can have in each place. "horizontal" pushes into the slope, and
#: "into" presses on the wall.
FORCE_DIRECTIONS = {
    Place.FLOOR: ("right", "left", "up", "down"),
    Place.SLOPE: ("up", "down", "horizontal"),
    Place.HANGING: ("up", "down"),
    Place.WALL: ("into", "up", "down"),
}
#: Directions a block can move in.
HEADINGS = {
    Place.FLOOR: ("right", "left"),
    Place.SLOPE: ("up", "down"),
    Place.HANGING: ("up", "down"),
    Place.WALL: ("up", "down"),
}
#: How neighbours can be joined.
ROPE, PULLEY, TOUCH, ROD = "rope", "pulley", "touch", "rod"


@dataclass(frozen=True, slots=True)
class Force:
    size: float
    direction: str
    #: Degrees away from the surface: positive pulls up off it, negative presses into it.
    #: For a force "into" a wall: degrees above the horizontal.
    angle: float = 0.0
    #: The letter the question uses for it, if that is not F.
    name: str = ""
    #: Stiffness of a spring through which this force pulls, if there is one.
    spring: float = 0.0


@dataclass(frozen=True, slots=True)
class Drag:
    """A force of fixed size that only ever opposes motion: air, brakes, a given friction."""

    size: float
    kind: str = "resistance"  # resistance, braking or friction


@dataclass(frozen=True, slots=True)
class Block:
    name: str
    mass: float
    place: Place
    #: Steepness of the slope in degrees; ignored elsewhere.
    angle: float = 0.0
    static: float = 0.0
    kinetic: float = 0.0
    forces: tuple[Force, ...] = ()
    speed: float = 0.0
    heading: str = ""
    drags: tuple[Drag, ...] = ()


@dataclass(frozen=True, slots=True)
class Tie:
    """What holds an end of the row to a wall: a rope, or a spring if it has a stiffness."""

    stiffness: float | None = None
    #: Metres longer than its natural length (negative: squashed). None: whatever holds it still.
    stretch: float | None = None
    #: Length without a load, when the question is about the spring's whole length.
    natural: float | None = None

    @property
    def is_spring(self) -> bool:
        return self.stiffness is not None


@dataclass(frozen=True, slots=True)
class After:
    """The moment to answer for: after so many seconds or metres, or at a certain speed."""

    amount: float
    unit: str  # "s", "m" or "m/s"


@dataclass(frozen=True, slots=True)
class Slot:
    """One value of a problem, so that it can be unknown, varied or shown in a box."""

    kind: str  # mass, angle, friction, force, tilt, drag, stiffness, stretch or speed
    block: int = 0
    #: Which of the block's forces or drags.
    number: int = 0


@dataclass(frozen=True, slots=True)
class Given:
    """Something known about the motion instead of about the forces."""

    #: "acceleration" (of ``value``), "steady" speed, on the point of "slipping", "rest", or
    #: the "period" of a swing on a spring.
    kind: str
    block: int = 0
    heading: str = ""
    value: float = 0.0


@dataclass(frozen=True, slots=True)
class Journey:
    """Constant-acceleration data: any three of start speed, end speed, distance and time."""

    block: int
    heading: str
    start: float | None = 0.0
    end: float | None = None
    distance: float | None = None
    time: float | None = None


@dataclass(frozen=True, slots=True)
class Problem:
    blocks: tuple[Block, ...]
    #: What joins each block to the next.
    joints: tuple[str, ...] = ()
    start: Tie | None = None
    end: Tie | None = None
    g: float = DEFAULT_G
    after: After | None = None
    #: The value written as "?", with a placeholder in its place.
    unknown: Slot | None = None
    given: Given | None = None
    journey: Journey | None = None
    #: How far above the ground the outermost hanging blocks start (by block), if it matters.
    ground: tuple[int, float] | None = None
    #: What the question asks for: a, T, N, f, v, s, t, R (force on the pulley)...
    find: tuple[str, ...] = field(default=())

    def index(self, name: str) -> int:
        return next(i for i, block in enumerate(self.blocks) if block.name == name)

    @property
    def tie(self) -> Tie | None:
        return self.start or self.end

    @property
    def pulleys(self) -> tuple[bool, ...]:
        return tuple(joint == PULLEY for joint in self.joints)


def names() -> Iterator[str]:
    yield from "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def group(problem: Problem, index: int) -> int:
    """How many pulleys come before this block."""
    return problem.joints[:index].count(PULLEY)


def climb(problem: Problem, index: int) -> float:
    """Degrees by which going forwards rises for this block (negative: it goes down)."""
    block = problem.blocks[index]
    if block.place is Place.FLOOR:
        return 0.0
    steepness = float(block.angle) if block.place is Place.SLOPE else 90.0
    # Without a pulley, a wall or ceiling holds a slope or a hanging row from its top end.
    before_top = group(problem, index) == 0
    rising = before_top if PULLEY in problem.joints else problem.start is None
    return steepness if rising else -steepness


def forward_sign(problem: Problem, index: int, direction: str) -> int:
    """+1 if ``direction`` points forwards for this block, −1 if backwards."""
    if direction in ("right", "left"):
        return 1 if direction == "right" else -1
    uphill = 1 if climb(problem, index) > 0 else -1
    return -uphill if direction == "down" else uphill


def heading_name(problem: Problem, index: int, sign: float) -> str:
    """The short word for forwards (or backwards): right, left, up or down."""
    if problem.blocks[index].place is Place.FLOOR:
        return "right" if sign > 0 else "left"
    return "up" if sign * climb(problem, index) > 0 else "down"


def direction_name(problem: Problem, index: int, sign: float) -> str:
    """Which way is forwards (or backwards) for this block, in words."""
    word = heading_name(problem, index, sign)
    place = problem.blocks[index].place
    if place is Place.FLOOR:
        return f"to the {word}"
    if place is Place.SLOPE:
        return f"{word} the slope"
    return f"{word} the wall" if place is Place.WALL else f"{word}wards"


def start_velocity(problem: Problem) -> float:
    """Forward velocity at the start, shared by the whole row."""
    for index, block in enumerate(problem.blocks):
        if block.speed:
            return float(block.speed) * forward_sign(problem, index, block.heading)
    return 0.0


def start_direction(problem: Problem) -> int:
    """Which way the row is moving at the start (0: it is not), even if no speed is given."""
    velocity = start_velocity(problem)
    if velocity:
        return 1 if velocity > 0 else -1
    if problem.given is not None and problem.given.kind == "steady":
        return forward_sign(problem, problem.given.block, problem.given.heading)
    return 0


def letters(problem: Problem) -> bool:
    """Whether any value is a letter instead of a number."""
    if is_letter(problem.g):
        return True
    values = []
    for block in problem.blocks:
        values += [block.mass, block.angle, block.static, block.kinetic, block.speed]
        values += [value for force in block.forces for value in (force.size, force.angle)]
        values += [drag.size for drag in block.drags]
    if problem.tie is not None:
        values += [problem.tie.stiffness or 0.0, problem.tie.stretch or 0.0]
    if problem.given is not None:
        values.append(problem.given.value)
    return any(is_letter(value) for value in values)


def _positive(value: float, what: str) -> None:
    if not math.isfinite(value) or value <= 0:
        raise ProblemError(f"{what} must be more than 0.")
    if value > 1e12 or value < 1e-12:
        raise ProblemError(f"{what} is far outside anything this app can draw or solve.")


def check(problem: Problem) -> Problem:
    """Return the problem if it is one this app can solve, or say what is wrong with it."""
    blocks = problem.blocks
    if not blocks:
        raise ProblemError("Add at least one block, such as 5 kg on floor.")
    if len(blocks) > MAX_BLOCKS:
        raise ProblemError(f"That is {len(blocks)} blocks; {MAX_BLOCKS} is the most.")
    if len({block.name for block in blocks}) < len(blocks):
        raise ProblemError("Two blocks have the same name.")
    if len(problem.joints) != len(blocks) - 1:
        raise ProblemError("Every two neighbouring blocks need one rope between them.")
    _positive(problem.g, "g")
    for block in blocks:
        _check_block(problem, block)
    _check_row(problem)
    _check_ties(problem)
    _check_speeds(problem)
    _check_question(problem)
    if problem.after is not None:
        _positive(problem.after.amount, "The time or distance after the start")
    return problem


def _check_block(problem: Problem, block: Block) -> None:
    name = block.name
    _positive(block.mass, f"The mass of {name}")
    if block.place is Place.SLOPE and not 0 < block.angle < 90:
        raise ProblemError(f"The slope under {name} must be between 0° and 90°.")
    if not (math.isfinite(block.static) and 0 <= block.kinetic <= block.static):
        raise ProblemError(
            f"For {name}, μk cannot be more than μs: sliding never takes more force than starting."
            if block.kinetic > block.static >= 0
            else f"The friction of {name} cannot be negative."
        )
    if block.place is Place.HANGING and block.static:
        raise ProblemError(f"{name} hangs in the air, so it has no friction.")
    for drag in block.drags:
        _positive(drag.size, f"The {drag.kind} on {name}")
    for force in block.forces:
        _positive(force.size, f"The force on {name}")
        if force.direction not in FORCE_DIRECTIONS[block.place]:
            allowed = ", ".join(FORCE_DIRECTIONS[block.place])
            raise ProblemError(f"A force on {name} can point: {allowed}.")
        if force.angle:
            along = force.direction in HEADINGS[block.place] and block.place in (
                Place.FLOOR,
                Place.SLOPE,
            )
            if not along and force.direction != "into":
                raise ProblemError(
                    f"Only a force along the surface can be tilted, so give the force on {name} "
                    "no angle."
                )
            if not -90 < force.angle < 90:
                raise ProblemError(f"The angle of the force on {name} must be less than 90°.")
    if block.speed:
        _positive(block.speed, f"The speed of {name}")
        if block.heading not in HEADINGS[block.place]:
            raise ProblemError(f"{name} can move: {' or '.join(HEADINGS[block.place])}.")


def _check_row(problem: Problem) -> None:
    blocks = problem.blocks
    if problem.joints.count(PULLEY) > 2:
        raise ProblemError("Two fixed pulleys are the most this app can draw.")
    if len(blocks) > 1 and any(block.place is Place.WALL for block in blocks):
        raise ProblemError("A block pressed against a wall has to be on its own.")
    for one, two, joint in zip(blocks, blocks[1:], problem.joints, strict=False):
        pair = f"{one.name} and {two.name}"
        alike = one.place is two.place and (
            one.place is not Place.SLOPE or math.isclose(one.angle, two.angle)
        )
        if joint == PULLEY:
            if one.place is Place.FLOOR and two.place is Place.FLOOR:
                raise ProblemError(
                    f"{pair} are both on the floor, so their rope needs no pulley. Write: — rope —"
                )
        elif not alike:
            if joint == ROPE:
                raise ProblemError(
                    f"The rope between {pair} has to change direction. Write: — rope over pulley —"
                )
            raise ProblemError(f"{pair} have to be on the same surface to touch or share a rod.")
        elif joint == TOUCH and one.place is Place.HANGING:
            raise ProblemError(f"{pair} hang in the air, so join them with a rope.")
    if problem.joints.count(PULLEY) == 2:
        for index, block in enumerate(blocks):
            if group(problem, index) == 1 and block.place is not Place.FLOOR:
                raise ProblemError(
                    f"{block.name} is between two pulleys, so it has to be on the floor (a table)."
                )


def _check_ties(problem: Problem) -> None:
    if problem.start is not None and problem.end is not None:
        raise ProblemError("Only one end can be tied to a wall.")
    tie = problem.tie
    if tie is not None and any(block.place is Place.WALL for block in problem.blocks):
        raise ProblemError("A block pressed against a wall cannot be tied up as well.")
    if tie is None or not tie.is_spring:
        return
    assert tie.stiffness is not None
    _positive(tie.stiffness, "The stiffness k of the spring")
    if tie.stretch is not None and not math.isfinite(tie.stretch):
        raise ProblemError("The stretch of the spring must be a number.")


def _check_speeds(problem: Problem) -> None:
    moving = [
        (block, block.speed * forward_sign(problem, index, block.heading))
        for index, block in enumerate(problem.blocks)
        if block.speed
    ]
    if not moving:
        return
    first, velocity = moving[0]
    for block, other in moving[1:]:
        if not math.isclose(other, velocity):
            raise ProblemError(
                f"{first.name} and {block.name} are joined, so they must move at the same "
                "speed. Give the speed once."
            )
    tie = problem.tie
    if tie is not None and not tie.is_spring:
        raise ProblemError(f"{first.name} is tied to the wall, so it cannot be moving.")
    if tie is not None and tie.stretch is None:
        raise ProblemError(
            "Say how far the spring is stretched when the block is moving: stretched 0 cm."
        )


def _check_question(problem: Problem) -> None:
    for about in (problem.given, problem.journey):
        if about is None or not about.heading:
            continue
        place = problem.blocks[about.block].place
        if about.heading not in HEADINGS[place]:
            name = problem.blocks[about.block].name
            raise ProblemError(f"{name} can move: {' or '.join(HEADINGS[place])}.")
    if problem.ground is not None:
        index, height = problem.ground
        _positive(height, "The height above the ground")
        ends = (0, len(problem.blocks) - 1)
        if problem.blocks[index].place is not Place.HANGING or index not in ends:
            raise ProblemError("Only a hanging block at an end of the row can reach the ground.")
