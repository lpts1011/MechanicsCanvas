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
    start_velocity,
)

from .chain import FREE, RIGID, ROPE, Chain, NoSolution, Outcome, Range, solve


@dataclass(frozen=True, slots=True)
class Arrow:
    """One force on a block, as drawn. ``x`` is to the right and ``y`` is up."""

    kind: str  # weight, normal, friction, tension, spring or applied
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

    @property
    def at_rest(self) -> bool:
        return not any(self.outcome.direction)


def unit(problem: Problem, index: int) -> tuple[float, float]:
    """The forward direction of a block."""
    angle = math.radians(climb(problem, index))
    return math.cos(angle), math.sin(angle)


def components(problem: Problem, index: int, force: Force) -> tuple[float, float]:
    """An applied force split into (forwards, away from the surface)."""
    block = problem.blocks[index]
    tilt = math.radians(force.angle)
    if block.place is Place.SLOPE and force.direction == "horizontal":
        slope = math.radians(block.angle)
        uphill = forward_sign(problem, index, "up")
        return uphill * force.size * math.cos(slope), -force.size * math.sin(slope)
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


def build_chain(problem: Problem, stretch: float | None = None) -> Chain:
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
    return Chain(
        mass=tuple(block.mass for block in problem.blocks),
        drive=tuple(
            weight_along(problem, index)
            + applied_along(problem, index)
            + spring_along(problem, index, stretch or 0.0)
            for index in range(count)
        ),
        grip=tuple(b.static * n for b, n in zip(problem.blocks, normals, strict=True)),
        drag=tuple(b.kinetic * n for b, n in zip(problem.blocks, normals, strict=True)),
        start=link if problem.start is not None else FREE,
        end=link if problem.end is not None else FREE,
    )


def rope_symbol(problem: Problem, link: int) -> str:
    """``T`` when there is one rope, otherwise ``T_AB`` or ``T_wall``."""
    count = len(problem.blocks)
    ropes = count - 1 + (problem.tie is not None and not problem.tie.is_spring)
    if ropes == 1:
        return "T"
    if link in (0, count):
        return "T_wall"
    return f"T_{problem.blocks[link - 1].name}{problem.blocks[link].name}"


def symbol(problem: Problem, letter: str, index: int) -> str:
    """``f`` for a single block, ``f_A`` when there are several."""
    return letter if len(problem.blocks) == 1 else f"{letter}_{problem.blocks[index].name}"


def force_symbols(problem: Problem, index: int) -> list[str]:
    block = problem.blocks[index]
    base = symbol(problem, "F", index)
    if len(block.forces) < 2:
        return [base] * len(block.forces)
    return [f"{base}{number}" for number in range(1, len(block.forces) + 1)]


def _span(low: float, high: float, tolerance: float) -> Range | None:
    return (low, high) if high - low > tolerance else None


def _arrows(
    problem: Problem,
    index: int,
    outcome: Outcome,
    normal: float,
    stretch: float | None,
    tolerance: float,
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
    rub = outcome.friction[index]
    span = _span(*outcome.friction_range[index], tolerance)
    if abs(rub) > tolerance or span:
        found.append(Arrow("friction", symbol(problem, "f", index), rub * ux, rub * uy, span))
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
            found.append(Arrow("tension", rope_symbol(problem, link), pull * ux, pull * uy, span))
    return tuple(found)


def analyse(
    problem: Problem,
    *,
    stretch: float | None = None,
    moving: Sequence[int] | None = None,
    loose: frozenset[int] = frozenset(),
) -> Analysis:
    """Work out the forces. Without ``moving``, the problem's own start speed decides."""
    chain = build_chain(problem, stretch)
    if moving is None:
        velocity = start_velocity(problem)
        moving = [(velocity > 0) - (velocity < 0)] * chain.count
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
            _arrows(problem, index, outcome, normals[index], stretch, chain.tolerance)
            for index in range(chain.count)
        ),
        stretch,
        span,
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
