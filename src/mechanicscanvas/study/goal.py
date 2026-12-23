"""Work backwards: which mass, slope, friction or force gives the result I want?"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace

from mechanicscanvas.domain.problem import Place, Problem, ProblemError, check
from mechanicscanvas.solver.forces import Analysis, analyse, rope_symbol

_POINTS = 480
_TILT_LIMIT = 89.9


@dataclass(frozen=True, slots=True)
class Change:
    """A value of the problem that may be varied."""

    kind: str  # mass, angle, friction, force, stiffness or stretch
    block: int = 0
    #: Which of the block's forces.
    number: int = 0


@dataclass(frozen=True, slots=True)
class Wanted:
    quantity: str  # acceleration, tension or stretch
    #: The rope, for a tension.
    link: int = 0


@dataclass(frozen=True, slots=True)
class GoalAnswer:
    #: Every value that reaches the target, smallest first.
    values: tuple[float, ...]
    #: Smallest and largest result any value can give; None if there was never one result.
    reachable: tuple[float, float] | None


@dataclass(frozen=True, slots=True)
class RestRange:
    """Values for which everything stays at rest. None: no limit on that side."""

    low: float | None
    high: float | None


def changes(problem: Problem) -> list[Change]:
    found = []
    for index, block in enumerate(problem.blocks):
        found.append(Change("mass", index))
        # Blocks joined without a pulley share one slope: offer its angle once.
        shares = index > 0 and not problem.pulleys[index - 1]
        if block.place is Place.SLOPE and not shares:
            found.append(Change("angle", index))
        if block.place is not Place.HANGING:
            found.append(Change("friction", index))
        found += [Change("force", index, number) for number in range(len(block.forces))]
    tie = problem.tie
    if tie is not None and tie.is_spring:
        found.append(Change("stiffness"))
        if tie.stretch:
            found.append(Change("stretch"))
    return found


def unit(change: Change) -> str:
    return {
        "mass": "kg",
        "angle": "°",
        "friction": "",
        "force": "N",
        "stiffness": "N/m",
        "stretch": "m",
    }[change.kind]


def current(problem: Problem, change: Change) -> float:
    block = problem.blocks[change.block]
    tie = problem.tie
    if change.kind == "mass":
        return block.mass
    if change.kind == "angle":
        return block.angle
    if change.kind == "friction":
        return block.static
    if change.kind == "force":
        return block.forces[change.number].size
    assert tie is not None and tie.stiffness is not None
    return tie.stiffness if change.kind == "stiffness" else abs(tie.stretch or 0.0)


def with_value(problem: Problem, change: Change, value: float) -> Problem:
    """The problem with that one value changed."""
    blocks = list(problem.blocks)
    block = blocks[change.block]
    if change.kind == "mass":
        blocks[change.block] = replace(block, mass=value)
    elif change.kind == "angle":
        index = change.block
        blocks[index] = replace(block, angle=value)
        while index < len(blocks) - 1 and not problem.pulleys[index]:
            index += 1
            blocks[index] = replace(blocks[index], angle=value)
    elif change.kind == "friction":
        # Keep μk the same fraction of μs.
        ratio = block.kinetic / block.static if block.static else 1.0
        blocks[change.block] = replace(block, static=value, kinetic=value * ratio)
    elif change.kind == "force":
        forces = list(block.forces)
        forces[change.number] = replace(forces[change.number], size=value)
        blocks[change.block] = replace(block, forces=tuple(forces))
    else:
        tie = problem.tie
        assert tie is not None
        if change.kind == "stiffness":
            tie = replace(tie, stiffness=value)
        else:
            tie = replace(tie, stretch=math.copysign(value, tie.stretch or 1.0))
        side = {"start": tie} if problem.start is not None else {"end": tie}
        return check(replace(problem, **side))  # type: ignore[arg-type]
    return check(replace(problem, blocks=tuple(blocks)))


def wants(problem: Problem) -> list[Wanted]:
    """The results that can be asked for."""
    found = [Wanted("acceleration")]
    count = len(problem.blocks)
    found += [Wanted("tension", link) for link in range(1, count)]
    tie = problem.tie
    if tie is not None and not tie.is_spring:
        found.append(Wanted("tension", 0 if problem.start is not None else count))
    if tie is not None and tie.is_spring and tie.stretch is None:
        found.append(Wanted("stretch"))
    return found


def want_name(problem: Problem, wanted: Wanted) -> str:
    if wanted.quantity == "tension":
        return f"tension {rope_symbol(problem, wanted.link)}"
    return "stretch of the spring" if wanted.quantity == "stretch" else "acceleration"


def _analysis(problem: Problem, change: Change, value: float) -> Analysis | None:
    try:
        return analyse(with_value(problem, change, value))
    except ProblemError:
        return None


def measure(result: Analysis, wanted: Wanted) -> float | None:
    """Size of the wanted quantity, or None where Newton's laws leave a range."""
    if wanted.quantity == "acceleration":
        return max(abs(a) for a in result.outcome.acceleration)
    if wanted.quantity == "stretch":
        return abs(result.stretch or 0.0)
    low, high = result.outcome.tension_range[wanted.link]
    if high - low > 1e-6 * (1.0 + abs(low)):
        return None
    return result.outcome.tension[wanted.link]


def _grid(change: Change) -> list[float]:
    if change.kind == "angle":
        return [0.1 + (_TILT_LIMIT - 0.1) * n / _POINTS for n in range(_POINTS + 1)]
    if change.kind == "friction":
        return [3.0 * n / _POINTS for n in range(_POINTS + 1)]
    low, high = {
        "mass": (1e-3, 1e5),
        "force": (1e-3, 1e6),
        "stiffness": (1e-1, 1e7),
        "stretch": (1e-4, 1e1),
    }[change.kind]
    return [low * (high / low) ** (n / _POINTS) for n in range(_POINTS + 1)]


def _halve(low: float, high: float, is_low: Callable[[float], bool]) -> float:
    for _ in range(80):
        middle = (low + high) / 2
        if is_low(middle):
            low = middle
        else:
            high = middle
    return (low + high) / 2


def find_value(problem: Problem, change: Change, wanted: Wanted, target: float) -> GoalAnswer:
    """Every value of ``change`` for which the wanted quantity has this size."""

    def result(value: float) -> float | None:
        found = _analysis(problem, change, value)
        return None if found is None else measure(found, wanted)

    points = [(value, result(value)) for value in _grid(change)]
    known = [size for _, size in points if size is not None]
    if not known:
        return GoalAnswer((), None)
    values: list[float] = []
    close = 1e-6 * max(1.0, target)
    for (low, one), (high, two) in zip(points, points[1:], strict=False):
        if one is None or two is None:
            continue
        if one == target:
            values.append(low)
        elif (one < target) != (two < target):
            below = one < target

            def is_low(value: float, below: bool = below) -> bool:
                size = result(value)
                return size is not None and (size < target) == below

            value = _halve(low, high, is_low)
            # Starting to slide makes the result jump; a jump past the target is no answer.
            size = result(value)
            if size is not None and abs(size - target) <= close:
                values.append(value)
    return GoalAnswer(tuple(values), (min(known), max(known)))


def rest_ranges(problem: Problem, change: Change) -> list[RestRange]:
    """Every stretch of values for which nothing moves."""

    def still(value: float) -> bool:
        found = _analysis(problem, change, value)
        return found is not None and found.at_rest

    grid = _grid(change)
    states = [still(value) for value in grid]
    ranges: list[RestRange] = []
    low: float | None = None
    inside = states[0]
    for (one, was), (two, now) in zip(
        zip(grid, states, strict=True), zip(grid[1:], states[1:], strict=True), strict=False
    ):
        if was == now:
            continue
        edge = _halve(one, two, lambda value, was=was: still(value) == was)  # type: ignore[misc]
        if now:
            low, inside = edge, True
        else:
            ranges.append(RestRange(low, edge))
            low, inside = None, False
    if inside:
        ranges.append(RestRange(low, None))
    return ranges
