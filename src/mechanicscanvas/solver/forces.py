"""From a problem to its forces: every arrow of every free-body diagram."""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

from mechanicscanvas.domain.problem import (
    Force,
    Place,
    Problem,
    ProblemError,
    climb,
    forward_sign,
    start_direction,
)
from mechanicscanvas.formatting import STYLE

from .chain import FREE, RIGID, ROD, ROPE, TOUCH, Chain, NoSolution, Outcome, Range, solve

_LINKS = {"rope": ROPE, "pulley": ROPE, "touch": TOUCH, "rod": ROD}


@dataclass(frozen=True, slots=True)
class Arrow:
    """One force on a block, as drawn. ``x`` is to the right and ``y`` is up."""

    kind: str  # weight, normal, friction, drag, tension, push, spring or applied
    symbol: str
    x: float
    y: float
    #: The sizes it may have, when Newton's laws do not settle on one.
    span: Range | None = None

    @property
    def size(self) -> float:
        return math.hypot(self.x, self.y)


@dataclass(frozen=True, slots=True)
class Analysis:
    """A problem at one moment, with all its forces."""

    problem: Problem
    chain: Chain
    outcome: Outcome
    normal: tuple[float, ...]
    arrows: tuple[tuple[Arrow, ...], ...]
    #: How far the spring is stretched, and how far it might be when friction helps to hold.
    stretch: float | None
    stretch_range: Range | None
    #: Blocks that have reached the ground and stay there.
    landed: frozenset[int] = frozenset()

    @property
    def at_rest(self) -> bool:
        return not any(self.outcome.direction)


def unit(problem: Problem, index: int) -> tuple[float, float]:
    """The forward direction of a block."""
    rise = climb(problem, index)
    if abs(rise) == 90.0:
        return 0.0, math.copysign(1.0, rise)
    angle = math.radians(rise)
    return math.cos(angle), math.sin(angle)


def components(problem: Problem, index: int, force: Force) -> tuple[float, float]:
    """An applied force split into (forwards, away from the surface)."""
    block = problem.blocks[index]
    tilt = math.radians(force.angle)
    if block.place is Place.SLOPE and force.direction == "horizontal":
        slope = math.radians(block.angle)
        uphill = forward_sign(problem, index, "up")
        return uphill * force.size * math.cos(slope), -force.size * math.sin(slope)
    if block.place is Place.WALL and force.direction == "into":
        return (
            forward_sign(problem, index, "up") * force.size * math.sin(tilt),
            -force.size * math.cos(tilt),
        )
    if block.place is Place.FLOOR and force.direction in ("up", "down"):
        return 0.0, force.size if force.direction == "up" else -force.size
    sign = forward_sign(problem, index, force.direction)
    return sign * force.size * math.cos(tilt), force.size * math.sin(tilt)


def weight(problem: Problem, index: int) -> float:
    return problem.blocks[index].mass * problem.g


def weight_along(problem: Problem, index: int) -> float:
    """The part of the weight that points forwards."""
    return -weight(problem, index) * math.sin(math.radians(climb(problem, index)))


def normal_force(problem: Problem, index: int) -> float:
    block = problem.blocks[index]
    if block.place is Place.HANGING:
        return 0.0
    press = 0.0
    if block.place is not Place.WALL:
        press = weight(problem, index) * math.cos(math.radians(climb(problem, index)))
    lift = sum(components(problem, index, force)[1] for force in block.forces)
    if lift > press * (1 + 1e-12):
        raise ProblemError(
            f"The pull lifts {block.name} off the surface: it pulls up with {lift:.4g} N, but only "
            f"{press:.4g} N holds {block.name} down. Use a smaller force or a smaller angle."
        )
    return max(0.0, press - lift)


def applied_along(problem: Problem, index: int) -> float:
    return sum(components(problem, index, force)[0] for force in problem.blocks[index].forces)


def spring_along(problem: Problem, index: int, stretch: float) -> float:
    """Forward force of the spring on this block; a stretched spring pulls to its wall."""
    tie = problem.tie
    if tie is None or tie.stiffness is None:
        return 0.0
    if problem.start is not None:
        return -tie.stiffness * stretch if index == 0 else 0.0
    return tie.stiffness * stretch if index == len(problem.blocks) - 1 else 0.0


def resistance(problem: Problem, index: int) -> float:
    """Forces of fixed size that oppose motion, all together."""
    return sum(float(drag.size) for drag in problem.blocks[index].drags)


def build_chain(
    problem: Problem, stretch: float | None = None, landed: frozenset[int] = frozenset()
) -> Chain:
    """``stretch`` overrides the spring's own, for a moment later in the motion."""
    tie = problem.tie
    if stretch is None and tie is not None:
        stretch = tie.stretch
    count = len(problem.blocks)
    normals = [normal_force(problem, index) for index in range(count)]
    link = FREE
    if tie is not None and not tie.is_spring:
        link = ROPE
    elif tie is not None and stretch is None:
        link = RIGID
    drive = [
        weight_along(problem, index)
        + applied_along(problem, index)
        + spring_along(problem, index, stretch or 0.0)
        for index in range(count)
    ]
    fixed = [resistance(problem, index) for index in range(count)]
    grip = [float(b.static) * n + r for b, n, r in zip(problem.blocks, normals, fixed, strict=True)]
    drag = [
        float(b.kinetic) * n + r for b, n, r in zip(problem.blocks, normals, fixed, strict=True)
    ]
    for index in landed:
        # The ground carries it and will not let it go on.
        drive[index] = 0.0
        grip[index] = drag[index] = 10 * sum(abs(value) for value in drive) + 1.0
    return Chain(
        mass=tuple(float(block.mass) for block in problem.blocks),
        drive=tuple(drive),
        grip=tuple(grip),
        drag=tuple(drag),
        start=link if problem.start is not None else FREE,
        end=link if problem.end is not None else FREE,
        joints=tuple(_LINKS[joint] for joint in problem.joints),
    )


def rope_symbol(problem: Problem, link: int) -> str:
    """``T`` when there is one rope, otherwise ``T_AB`` or ``T_wall``; ``C`` for a contact."""
    count = len(problem.blocks)
    if link not in (0, count) and problem.joints[link - 1] == "touch":
        letter, alike = "C", problem.joints.count("touch")
    else:
        letter = "T"
        alike = sum(joint != "touch" for joint in problem.joints)
        alike += problem.tie is not None and not problem.tie.is_spring
    if alike == 1:
        return letter
    if link in (0, count):
        return f"{letter}_wall"
    return f"{letter}_{problem.blocks[link - 1].name}{problem.blocks[link].name}"


def symbol(problem: Problem, letter: str, index: int) -> str:
    """``f`` for a single block, ``f_A`` when there are several, in the reader's own notation."""
    return named(letter, "" if len(problem.blocks) == 1 else problem.blocks[index].name)


def named(letter: str, block: str = "") -> str:
    """The symbol for a kind of force: N, R or F_N; W, mg or F_g."""
    if letter == "W" and STYLE.weight == "mg":
        return f"m_{block} g" if block else "m g"
    chosen = {"N": STYLE.normal, "f": STYLE.friction, "W": STYLE.weight}.get(letter, letter)
    if not block:
        return chosen
    return f"{chosen}{block}" if "_" in chosen else f"{chosen}_{block}"


def force_symbols(problem: Problem, index: int) -> list[str]:
    block = problem.blocks[index]
    base = symbol(problem, "F", index)
    plain = [force for force in block.forces if not force.name]
    names = []
    for force in block.forces:
        if force.name:
            names.append(force.name)
        else:
            names.append(base if len(plain) == 1 else f"{base}{len(names) + 1}")
    return names


def _span(low: float, high: float, tolerance: float) -> Range | None:
    return (low, high) if high - low > tolerance else None


def _arrows(
    problem: Problem,
    index: int,
    outcome: Outcome,
    normal: float,
    stretch: float | None,
    tolerance: float,
    landed: frozenset[int],
) -> tuple[Arrow, ...]:
    block = problem.blocks[index]
    ux, uy = unit(problem, index)
    nx, ny = -uy, ux
    found = [Arrow("weight", symbol(problem, "W", index), 0.0, -weight(problem, index))]
    if block.place is not Place.HANGING:
        found.append(Arrow("normal", symbol(problem, "N", index), normal * nx, normal * ny))
    for name, force in zip(force_symbols(problem, index), block.forces, strict=True):
        along, away = components(problem, index, force)
        found.append(Arrow("applied", name, along * ux + away * nx, along * uy + away * ny))
    if index in landed:
        found.append(Arrow("normal", symbol(problem, "N", index), 0.0, weight(problem, index)))
        return tuple(found)
    found += _opposing(problem, index, outcome, normal, tolerance)
    tie = problem.tie
    for link, sign in ((index, -1.0), (index + 1, 1.0)):
        at_wall = link in (0, len(problem.blocks))
        pull = outcome.tension[link] * sign
        span = _span(*outcome.tension_range[link], tolerance)
        if at_wall and tie is not None and tie.is_spring:
            if (problem.start is not None) != (link == 0):
                continue
            if tie.stretch is not None or stretch is not None and not outcome.tight[link]:
                pull = spring_along(problem, index, stretch or 0.0)
                span = None
            if abs(pull) > tolerance or span:
                found.append(Arrow("spring", "F_s", pull * ux, pull * uy, span))
        elif abs(pull) > tolerance or span:
            touching = not at_wall and problem.joints[link - 1] == "touch"
            if touching or outcome.tension[link] < 0:
                name = rope_symbol(problem, link)
                found.append(Arrow("push", name, pull * ux, pull * uy, span))
                continue
            found.append(Arrow("tension", rope_symbol(problem, link), pull * ux, pull * uy, span))
    return tuple(found)


#: Symbols for forces of fixed size that oppose motion.
DRAG_SYMBOLS = {"resistance": "R", "braking": "B", "friction": "f"}


def drag_symbol(problem: Problem, index: int, number: int) -> str:
    drags = problem.blocks[index].drags
    letter = DRAG_SYMBOLS[drags[number].kind]
    alike = [n for n, drag in enumerate(drags) if drag.kind == drags[number].kind]
    base = symbol(problem, letter, index)
    return base if len(alike) == 1 else f"{base}{alike.index(number) + 1}"


def _opposing(
    problem: Problem, index: int, outcome: Outcome, normal: float, tolerance: float
) -> list[Arrow]:
    """Friction and resistance on a block. When sliding, each has its own full size."""
    block = problem.blocks[index]
    ux, uy = unit(problem, index)
    total = outcome.friction[index]
    span = _span(*outcome.friction_range[index], tolerance)
    if abs(total) <= tolerance and not span:
        return []
    rubs = float(block.static) * normal > 0
    if not block.drags or not outcome.run_of(index).direction:
        # At rest nothing tells friction and resistance apart, so they are one arrow.
        name = "f" if rubs or not block.drags else DRAG_SYMBOLS[block.drags[0].kind]
        kind = "friction" if name == "f" else "drag"
        return [Arrow(kind, symbol(problem, name, index), total * ux, total * uy, span)]
    sign = 1.0 if total > 0 else -1.0
    found = []
    if rubs and block.kinetic:
        rub = sign * float(block.kinetic) * normal
        found.append(Arrow("friction", symbol(problem, "f", index), rub * ux, rub * uy))
    for number, drag in enumerate(block.drags):
        kind = "friction" if drag.kind == "friction" else "drag"
        size = sign * float(drag.size)
        found.append(Arrow(kind, drag_symbol(problem, index, number), size * ux, size * uy))
    return found


def analyse(
    problem: Problem,
    *,
    stretch: float | None = None,
    moving: Sequence[int] | None = None,
    loose: frozenset[int] = frozenset(),
    landed: frozenset[int] = frozenset(),
) -> Analysis:
    """Work out the forces. Without ``moving``, the problem's own start speed decides."""
    chain = build_chain(problem, stretch, landed)
    if moving is None:
        moving = [start_direction(problem)] * chain.count
    try:
        outcome = solve(chain, moving, loose)
    except NoSolution:
        raise ProblemError(
            "These forces have no consistent answer. Check the friction values: "
            "μs much larger than μk can do this."
        ) from None
    normals = tuple(normal_force(problem, index) for index in range(chain.count))
    tie = problem.tie
    span: Range | None = None
    if tie is not None and tie.stiffness is not None:
        if stretch is None:
            stretch = tie.stretch
        if stretch is None:
            link = 0 if problem.start is not None else chain.count
            stretch = outcome.tension[link] / tie.stiffness
            low, high = outcome.tension_range[link]
            span = _span(low / tie.stiffness, high / tie.stiffness, 1e-12)
    result = Analysis(
        problem,
        chain,
        outcome,
        normals,
        tuple(
            _arrows(problem, index, outcome, normals[index], stretch, chain.tolerance, landed)
            for index in range(chain.count)
        ),
        stretch,
        span,
        landed,
    )
    _check_newton(result)
    return result


def _check_newton(result: Analysis) -> None:
    """Add up the drawn arrows of every block: they must give exactly its m × a.

    This does not trust the solver: it uses the arrows themselves, in plain x and y.
    A wrong diagram is worse than none.
    """
    allowed = 1e-6 * (1.0 + sum(arrow.size for arrows in result.arrows for arrow in arrows))
    for index, block in enumerate(result.problem.blocks):
        ux, uy = unit(result.problem, index)
        push = block.mass * result.outcome.acceleration[index]
        x = sum(arrow.x for arrow in result.arrows[index])
        y = sum(arrow.y for arrow in result.arrows[index])
        if abs(x - push * ux) > allowed or abs(y - push * uy) > allowed:
            raise ProblemError(
                f"The forces on {block.name} did not add up when checked, so no answer is shown."
            )
