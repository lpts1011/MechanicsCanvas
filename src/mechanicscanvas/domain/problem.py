"""A force problem: blocks in a row, joined by ropes and pulleys, perhaps tied to a wall.

Blocks are listed from left to right. Going along the row is "forwards"; every block
can only move forwards or backwards along its own surface, or up and down if it hangs.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum

MAX_BLOCKS = 6
DEFAULT_G = 9.8


class ProblemError(ValueError):
    """The problem cannot be set up or solved; the message says what to change."""


class Place(StrEnum):
    FLOOR = "floor"
    SLOPE = "slope"
    HANGING = "hanging"


#: Directions a force can have in each place. "horizontal" pushes into the slope.
FORCE_DIRECTIONS = {
    Place.FLOOR: ("right", "left", "up", "down"),
    Place.SLOPE: ("up", "down", "horizontal"),
    Place.HANGING: ("up", "down"),
}
#: Directions a block can move in.
HEADINGS = {
    Place.FLOOR: ("right", "left"),
    Place.SLOPE: ("up", "down"),
    Place.HANGING: ("up", "down"),
}


@dataclass(frozen=True, slots=True)
class Force:
    size: float
    direction: str
    #: Degrees away from the surface: positive pulls up off it, negative presses into it.
    angle: float = 0.0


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


@dataclass(frozen=True, slots=True)
class Tie:
    """What holds an end of the row to a wall: a rope, or a spring if it has a stiffness."""

    stiffness: float | None = None
    #: Metres longer than its natural length (negative: squashed). None: whatever holds it still.
    stretch: float | None = None

    @property
    def is_spring(self) -> bool:
        return self.stiffness is not None


@dataclass(frozen=True, slots=True)
class After:
    """The moment to answer for: so many seconds, or so many metres, after the start."""

    amount: float
    unit: str  # "s" or "m"


@dataclass(frozen=True, slots=True)
class Problem:
    blocks: tuple[Block, ...]
    #: For each pair of neighbours, whether their rope goes over a pulley.
    pulleys: tuple[bool, ...] = ()
    start: Tie | None = None
    end: Tie | None = None
    g: float = DEFAULT_G
    after: After | None = None

    def index(self, name: str) -> int:
        return next(i for i, block in enumerate(self.blocks) if block.name == name)

    @property
    def tie(self) -> Tie | None:
        return self.start or self.end


def names() -> Iterator[str]:
    yield from "ABCDEFGHIJKLMNOPQRSTUVWXYZ"


def group(problem: Problem, index: int) -> int:
    """How many pulleys come before this block."""
    return sum(problem.pulleys[:index])


def climb(problem: Problem, index: int) -> float:
    """Degrees by which going forwards rises for this block (negative: it goes down)."""
    block = problem.blocks[index]
    if block.place is Place.FLOOR:
        return 0.0
    steepness = 90.0 if block.place is Place.HANGING else block.angle
    # Without a pulley, a wall or ceiling holds a slope or a hanging row from its top end.
    before_top = group(problem, index) == 0
    rising = before_top if any(problem.pulleys) else problem.start is None
    return steepness if rising else -steepness


def forward_sign(problem: Problem, index: int, direction: str) -> int:
    """+1 if ``direction`` points forwards for this block, −1 if backwards."""
    if direction in ("right", "left"):
        return 1 if direction == "right" else -1
    uphill = 1 if climb(problem, index) > 0 else -1
    return -uphill if direction == "down" else uphill


def direction_name(problem: Problem, index: int, sign: float) -> str:
    """Which way is forwards (or backwards) for this block, in words."""
    block = problem.blocks[index]
    if block.place is Place.FLOOR:
        return "to the right" if sign > 0 else "to the left"
    word = "up" if sign * climb(problem, index) > 0 else "down"
    return f"{word} the slope" if block.place is Place.SLOPE else f"{word}wards"


def start_velocity(problem: Problem) -> float:
    """Forward velocity at the start, shared by the whole row."""
    for index, block in enumerate(problem.blocks):
        if block.speed:
            return block.speed * forward_sign(problem, index, block.heading)
    return 0.0


def _positive(value: float, what: str) -> None:
    if not math.isfinite(value) or value <= 0:
        raise ProblemError(f"{what} must be more than 0.")


def check(problem: Problem) -> Problem:
    """Return the problem if it is one this app can solve, or say what is wrong with it."""
    blocks = problem.blocks
    if not blocks:
        raise ProblemError("Add at least one block, such as 5 kg on floor.")
    if len(blocks) > MAX_BLOCKS:
        raise ProblemError(f"That is {len(blocks)} blocks; {MAX_BLOCKS} is the most.")
    if len({block.name for block in blocks}) < len(blocks):
        raise ProblemError("Two blocks have the same name.")
    if len(problem.pulleys) != len(blocks) - 1:
        raise ProblemError("Every two neighbouring blocks need one rope between them.")
    _positive(problem.g, "g")
    for index, block in enumerate(blocks):
        _check_block(problem, index, block)
    _check_row(problem)
    _check_ties(problem)
    _check_speeds(problem)
    if problem.after is not None:
        _positive(problem.after.amount, "The time or distance after the start")
    return problem


def _check_block(problem: Problem, index: int, block: Block) -> None:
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
    for force in block.forces:
        _positive(force.size, f"The force on {name}")
        if force.direction not in FORCE_DIRECTIONS[block.place]:
            allowed = ", ".join(FORCE_DIRECTIONS[block.place])
            raise ProblemError(f"A force on {name} can point: {allowed}.")
        if force.angle:
            along = force.direction in HEADINGS[block.place] and block.place is not Place.HANGING
            if not along:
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
    if sum(problem.pulleys) > 2:
        raise ProblemError("Two pulleys are the most this app can draw.")
    for one, two, pulley in zip(blocks, blocks[1:], problem.pulleys, strict=False):
        pair = f"{one.name} and {two.name}"
        if pulley:
            if one.place is Place.FLOOR and two.place is Place.FLOOR:
                raise ProblemError(
                    f"{pair} are both on the floor, so their rope needs no pulley. Write: — rope —"
                )
        elif one.place is not two.place or (
            one.place is Place.SLOPE and not math.isclose(one.angle, two.angle)
        ):
            raise ProblemError(
                f"The rope between {pair} has to change direction. Write: — rope over pulley —"
            )
    if sum(problem.pulleys) == 2:
        for index, block in enumerate(blocks):
            if group(problem, index) == 1 and block.place is not Place.FLOOR:
                raise ProblemError(
                    f"{block.name} is between two pulleys, so it has to be on the floor (a table)."
                )


def _check_ties(problem: Problem) -> None:
    if problem.start is not None and problem.end is not None:
        raise ProblemError("Only one end can be tied to a wall.")
    tie = problem.tie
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
                f"The rope joins {first.name} and {block.name}, so they must move at the same "
                "speed along it. Give the speed once."
            )
    tie = problem.tie
    if tie is not None and not tie.is_spring:
        raise ProblemError(f"{first.name} is tied to the wall, so it cannot be moving.")
    if tie is not None and tie.stretch is None:
        raise ProblemError(
            "Say how far the spring is stretched when the block is moving: stretched 0 cm."
        )
