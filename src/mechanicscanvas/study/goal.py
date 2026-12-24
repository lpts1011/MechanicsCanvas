"""Varying one value of a problem: filling it in, and finding the one that gives a result."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from mechanicscanvas.domain.problem import (
    Force,
    Given,
    Place,
    Problem,
    ProblemError,
    Slot,
    check,
    direction_name,
    heading_name,
)
from mechanicscanvas.solver.forces import Analysis, analyse, rope_symbol

_POINTS = 480
UNITS = {
    "mass": "kg",
    "angle": "°",
    "friction": "",
    "force": "N",
    "tilt": "°",
    "drag": "N",
    "stiffness": "N/m",
    "stretch": "m",
    "speed": "m/s",
}


@dataclass(frozen=True, slots=True)
class Wanted:
    quantity: str  # rest, acceleration, tension or stretch
    #: The rope, for a tension.
    link: int = 0


@dataclass(frozen=True, slots=True)
class Found:
    value: float
    #: What happens then, such as "A down the slope".
    detail: str = ""


@dataclass(frozen=True, slots=True)
class GoalAnswer:
    values: tuple[Found, ...]
    #: In words: the range for rest, or why nothing fits.
    text: str = ""


def slots(problem: Problem) -> list[Slot]:
    """Every value that can be varied or left unknown."""
    found = []
    for index, block in enumerate(problem.blocks):
        found.append(Slot("mass", index))
        # Blocks joined without a pulley share one slope: offer its angle once.
        shares = index > 0 and problem.joints[index - 1] != "pulley"
        if block.place is Place.SLOPE and not shares:
            found.append(Slot("angle", index))
        if block.place is not Place.HANGING:
            found.append(Slot("friction", index))
        for number, force in enumerate(block.forces):
            found.append(Slot("force", index, number))
            if force.angle:
                found.append(Slot("tilt", index, number))
        found += [Slot("drag", index, number) for number in range(len(block.drags))]
    tie = problem.tie
    if tie is not None and tie.is_spring:
        found.append(Slot("stiffness"))
        if tie.stretch:
            found.append(Slot("stretch"))
    return found


def unit(slot: Slot) -> str:
    return UNITS[slot.kind]


def current(problem: Problem, slot: Slot) -> float:
    block = problem.blocks[slot.block]
    tie = problem.tie
    if slot.kind == "mass":
        return block.mass
    if slot.kind == "angle":
        return block.angle
    if slot.kind == "friction":
        return block.static
    if slot.kind == "force":
        return block.forces[slot.number].size
    if slot.kind == "tilt":
        return block.forces[slot.number].angle
    if slot.kind == "drag":
        return block.drags[slot.number].size
    if slot.kind == "speed":
        return block.speed
    assert tie is not None and tie.stiffness is not None
    return tie.stiffness if slot.kind == "stiffness" else abs(tie.stretch or 0.0)


def with_value(problem: Problem, slot: Slot, value: float) -> Problem:
    """The problem with that one value changed."""
    blocks = list(problem.blocks)
    block = blocks[slot.block]
    if slot.kind == "mass":
        block = replace(block, mass=value)
    elif slot.kind == "angle":
        block = replace(block, angle=value)
        # One slope has one angle, whichever of its blocks was asked about.
        for step in (1, -1):
            index = slot.block
            while 0 <= index + step < len(blocks):
                if problem.joints[min(index, index + step)] == "pulley":
                    break
                index += step
                blocks[index] = replace(blocks[index], angle=value)
    elif slot.kind == "friction":
        # Keep μk the same fraction of μs.
        ratio = float(block.kinetic) / float(block.static) if block.static else 1.0
        kinetic = value if ratio == 1.0 else float(value) * ratio
        block = replace(block, static=value, kinetic=kinetic)
    elif slot.kind in ("force", "tilt"):
        forces = list(block.forces)
        old: Force = forces[slot.number]
        forces[slot.number] = (
            replace(old, size=value) if slot.kind == "force" else replace(old, angle=value)
        )
        block = replace(block, forces=tuple(forces))
    elif slot.kind == "drag":
        drags = list(block.drags)
        drags[slot.number] = replace(drags[slot.number], size=value)
        block = replace(block, drags=tuple(drags))
    elif slot.kind == "speed":
        block = replace(block, speed=value)
    else:
        tie = problem.tie
        assert tie is not None
        if slot.kind == "stiffness":
            tie = replace(tie, stiffness=value)
        else:
            tie = replace(tie, stretch=math.copysign(value, tie.stretch or 1.0))
        side = {"start": tie} if problem.start is not None else {"end": tie}
        return check(replace(problem, **side))  # type: ignore[arg-type]
    blocks[slot.block] = block
    return check(replace(problem, blocks=tuple(blocks)))


def wants(problem: Problem) -> list[Wanted]:
    """The results that can be asked for."""
    found = [Wanted("rest"), Wanted("acceleration")]
    count = len(problem.blocks)
    found += [Wanted("tension", link) for link in range(1, count)]
    tie = problem.tie
    if tie is not None and not tie.is_spring:
        found.append(Wanted("tension", 0 if problem.start is not None else count))
    if tie is not None and tie.is_spring and tie.stretch is None:
        found.append(Wanted("stretch"))
    return found


def want_name(problem: Problem, wanted: Wanted) -> str:
    if wanted.quantity == "rest":
        return "everything at rest"
    if wanted.quantity == "tension":
        name = rope_symbol(problem, wanted.link)
        return f"contact force {name}" if name.startswith("C") else f"tension {name}"
    return "stretch of the spring" if wanted.quantity == "stretch" else "acceleration"


def _measure(result: Analysis, wanted: Wanted) -> float | None:
    """Size of the wanted quantity, or None where Newton's laws leave a range."""
    if wanted.quantity == "stretch":
        return abs(result.stretch or 0.0)
    low, high = result.outcome.tension_range[wanted.link]
    if high - low > 1e-6 * (1.0 + abs(low)):
        return None
    return abs(result.outcome.tension[wanted.link])


def find_value(problem: Problem, slot: Slot, wanted: Wanted, target: float = 0.0) -> GoalAnswer:
    """Every value of ``slot`` that gives the wanted result, or why there is none."""
    from .settle import NAMES, settle

    problem = replace(problem, given=None, journey=None, unknown=slot)
    if wanted.quantity == "rest" or (wanted.quantity == "acceleration" and not target):
        try:
            answer = settle(replace(problem, given=Given("rest"))).answers[0]
        except ProblemError as error:
            return GoalAnswer((), str(error))
        single = () if answer.value is None else (Found(answer.value, "at rest"),)
        return GoalAnswer(single, f"Everything stays at rest for a {answer.name} of {answer.text}.")
    if wanted.quantity == "acceleration":
        found = []
        reason = ""
        for sign in (1, -1):
            # Both ways are tried, so a minus sign adds nothing.
            given = Given("acceleration", 0, heading_name(problem, 0, sign), abs(target))
            try:
                value = settle(replace(problem, given=given)).answers[0].value
            except ProblemError as error:
                reason = reason or str(error)
                continue
            # The equation assumes that it moves; with too much friction it would not.
            if value is not None and _really_gives(problem, slot, value, sign * abs(target)):
                found.append(Found(value, _all_ways(problem, sign)))
        if found:
            return GoalAnswer(tuple(sorted(found, key=lambda item: item.value)))
        if "cancels" in reason:
            return GoalAnswer((), reason)
        return GoalAnswer((), f"No {NAMES[slot.kind]} gives that acceleration.")
    return _search(replace(problem, unknown=None), slot, wanted, target)


def _really_gives(problem: Problem, slot: Slot, value: float, wanted: float) -> bool:
    try:
        made = analyse(with_value(replace(problem, unknown=None), slot, value))
    except ProblemError:
        return False
    a = made.outcome.acceleration[0]
    return math.isclose(a, wanted, rel_tol=1e-6)


def _all_ways(problem: Problem, sign: int) -> str:
    if len(problem.blocks) == 1:
        return direction_name(problem, 0, sign)
    return f"{problem.blocks[0].name} {direction_name(problem, 0, sign)}"


def _search(problem: Problem, slot: Slot, wanted: Wanted, target: float) -> GoalAnswer:
    """Tensions can depend on a value in any way, so look along a grid and narrow down."""

    def result(value: float) -> float | None:
        try:
            return _measure(analyse(with_value(problem, slot, value)), wanted)
        except ProblemError:
            return None

    points = [(value, result(value)) for value in _grid(slot)]
    known = [size for _, size in points if size is not None]
    if not known:
        return GoalAnswer((), "Newton's laws do not settle on one value for that here.")
    if max(known) - min(known) <= 1e-9 * (1.0 + max(known)):
        return GoalAnswer((), f"It is {known[0]:.4g} whatever that value is.")
    values: list[Found] = []
    for (low, one), (high, two) in zip(points, points[1:], strict=False):
        if one is None or two is None or (one < target) == (two < target):
            continue
        below = one < target
        for _ in range(80):
            middle = (low + high) / 2
            size = result(middle)
            if size is not None and (size < target) == below:
                low = middle
            else:
                high = middle
        # Starting to slide makes the result jump; a jump past the target is no answer.
        size = result(high)
        if size is not None and abs(size - target) <= 1e-6 * max(1.0, target):
            values.append(Found(high))
    if values:
        return GoalAnswer(tuple(values[:4]))
    return GoalAnswer(
        (),
        f"Nothing gives that. With everything else as it is, it lies between about "
        f"{min(known):.3g} and {max(known):.3g} N.",
    )


def _grid(slot: Slot) -> list[float]:
    if slot.kind in ("angle", "tilt"):
        return [0.1 + 89.8 * n / _POINTS for n in range(_POINTS + 1)]
    if slot.kind == "friction":
        return [3.0 * n / _POINTS for n in range(_POINTS + 1)]
    low, high = {
        "mass": (1e-3, 1e5),
        "force": (1e-3, 1e6),
        "drag": (1e-3, 1e6),
        "stiffness": (1e-1, 1e7),
        "stretch": (1e-4, 1e1),
        "speed": (1e-3, 1e3),
    }[slot.kind]
    return [low * (high / low) ** (n / _POINTS) for n in range(_POINTS + 1)]
