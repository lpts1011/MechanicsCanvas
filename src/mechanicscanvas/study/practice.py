"""Make another problem of the same kind with new numbers.

Numbers are drawn at random, but only friendly ones, and a draw is thrown away if the answer
would be silly, borderline or the same as before. Where friction may or may not hold, half of
the problems move and the others stay at rest, so that it always has to be checked.
"""

from __future__ import annotations

import math
import random
import re
from collections.abc import Callable
from dataclasses import replace

from mechanicscanvas.domain.problem import (
    PULLEY,
    Block,
    Force,
    Given,
    Journey,
    Problem,
    ProblemError,
    Slot,
    Tie,
    check,
    start_velocity,
)
from mechanicscanvas.domain.special import (
    Carried,
    Knot,
    Lift,
    Movable,
    Pull,
    Special,
    Stack,
    check_special,
)
from mechanicscanvas.domain.values import Letter
from mechanicscanvas.solver.forces import analyse

from .notation import Case, write
from .solution import Solution

#: How many draws to make before asking for a little less.
_TRIES = 150
#: Friction this close to its limit makes a problem depend on rounding.
_BORDERLINE = 0.08
_LARGEST_ACCELERATION = 9.0
_SMALLEST_FORCE = 0.5


def another(case: Case, seed: int) -> Case:
    """A similar problem with friendly numbers; the same seed gives the same problem.

    A problem that has only letters has no numbers to change, so it comes back as it is.
    """
    rng = random.Random(f"{seed}|{write(case)}")
    before = _solved(case)
    # Whether it should move is decided first, so that both kinds turn up equally often.
    moves = None if before is None else _moves(before)
    if _open(case):
        moves = rng.random() < 0.55
    # Ask for everything first; then let it move or not; then allow the old answer, which cannot
    # change for something in free fall. The last round takes anything that can be solved.
    for strictness in (3, 2, 1, 0):
        for _ in range(_TRIES):
            try:
                drawn = _draw(case, rng)
            except ProblemError:
                continue
            if write(drawn) == write(case):
                continue
            after = _solved(drawn)
            if after is None or strictness and not _sensible(drawn, after, before):
                continue
            if strictness >= 2 and _same_answers(after, before):
                continue
            if strictness == 3 and moves is not None and _moves(after) != moves:
                continue
            return drawn
    return case


def _solved(case: Case) -> Solution | None:
    from .worked import solve

    try:
        return solve(case)
    except ProblemError:
        return None


# ----- Friendly numbers ---------------------------------------------------------------------


def _step(size: float, *, force: bool = False) -> float:
    """The step between friendly numbers of about this size: 0.5 near 3, 1 near 12, 5 near 60.

    Forces go in larger steps: 1 near 5, 2 near 20, 5 near 40.
    """
    power = 10.0 ** math.floor(math.log10(size))
    lead = size / power
    if force and 1 <= power <= 10:
        return power * (0.5 if lead >= 3 else 0.2) if power == 10 else 1.0
    if power >= 10:
        return power * (0.1 if lead < 3 else 0.5)
    return power * 0.5 if power >= 1 else power


def _near(
    rng: random.Random,
    value: float,
    low: float = 0.55,
    high: float = 1.7,
    *,
    force: bool = False,
) -> float:
    """A friendly number of about the size of ``value``."""
    if not value or isinstance(value, Letter):
        return value
    size = abs(float(value)) * rng.uniform(low, high)
    step = _step(size, force=force)
    found = max(step, round(size / step) * step)
    return math.copysign(float(f"{found:.6g}"), value)


def _angle(rng: random.Random, value: float, least: int = 10, most: int = 70) -> float:
    """A multiple of 5° within 20° of the old one."""
    if not value or isinstance(value, Letter):
        return value
    size = abs(float(value))
    choices = [a for a in range(least, most + 1, 5) if abs(a - size) <= 20 and a != size]
    return math.copysign(float(rng.choice(choices or [30])), value)


def _coefficient(rng: random.Random, value: float) -> float:
    """A multiple of 0.05 within 0.2 of the old one."""
    low, high = max(1, round((value - 0.2) / 0.05)), min(18, round((value + 0.2) / 0.05))
    return round(rng.randint(min(low, high), high) * 0.05, 2)


def _frictions(rng: random.Random, static: float, kinetic: float) -> tuple[float, float]:
    """New μs and μk; one value for both stays one value."""
    if isinstance(static, Letter) or isinstance(kinetic, Letter) or not static:
        return static, kinetic
    new = _coefficient(rng, static)
    if static == kinetic:
        return new, new
    if not kinetic:
        return new, 0.0
    least = round(rng.choice([1, 2, 3]) * 0.05, 2)
    return max(new, 0.1), round(max(0.05, max(new, 0.1) - least), 2)


def _mass(rng: random.Random, value: float) -> float:
    """A letter such as 2m can become 3m; a bare m stays m."""
    if isinstance(value, Letter) and value.factor != 1:
        return Letter(value.name, value.unit, rng.choice([2, 3, 4, 5]))
    return _near(rng, value)


# ----- Blocks in a row ----------------------------------------------------------------------


def _draw(case: Case, rng: random.Random) -> Case:
    return _row(case, rng) if isinstance(case, Problem) else check_special(_special(case, rng))


def _row(problem: Problem, rng: random.Random) -> Problem:
    """Every number new, everything else as it was."""

    def hidden(kind: str, block: int = 0, number: int = 0) -> bool:
        return problem.unknown == Slot(kind, block, number)

    # Blocks on the same surface keep one angle, and equal frictions stay equal.
    angles: dict[tuple[int, float], float] = {}
    frictions: dict[tuple[float, float], tuple[float, float]] = {}
    speed = next((b.speed for b in problem.blocks if b.speed), 0.0)
    new_speed = _near(rng, speed)
    blocks: list[Block] = []
    for index, block in enumerate(problem.blocks):
        surface = (problem.joints[:index].count(PULLEY), float(block.angle))
        if surface not in angles:
            angles[surface] = (
                block.angle
                if hidden("angle", index)
                else _angle(rng, block.angle, 10 if block.angle >= 10 else 5)
            )
        pair = (float(block.static), float(block.kinetic))
        if pair not in frictions:
            frictions[pair] = _frictions(rng, block.static, block.kinetic)
        rub = (block.static, block.kinetic) if hidden("friction", index) else frictions[pair]
        forces = tuple(
            _force(
                force,
                rng,
                size=not hidden("force", index, n),
                tilt=not hidden("tilt", index, n),
            )
            for n, force in enumerate(block.forces)
        )
        drags = tuple(
            drag
            if hidden("drag", index, n)
            else replace(drag, size=_near(rng, drag.size, force=True))
            for n, drag in enumerate(block.drags)
        )
        blocks.append(
            replace(
                block,
                mass=block.mass if hidden("mass", index) else _mass(rng, block.mass),
                angle=angles[surface],
                static=rub[0],
                kinetic=rub[1],
                forces=forces,
                drags=drags,
                speed=new_speed if block.speed else 0.0,
            )
        )
    after = problem.after
    if after is not None:
        after = replace(after, amount=_near(rng, after.amount))
    ground = problem.ground
    if ground is not None:
        ground = (ground[0], round(rng.randint(4, 30) * 0.1, 1))
    return check(
        replace(
            problem,
            blocks=tuple(blocks),
            start=_tie(problem.start, rng, hidden("stiffness")),
            end=_tie(problem.end, rng, hidden("stiffness")),
            after=after,
            given=_given(problem.given, rng),
            journey=_journey(problem.journey, rng),
            ground=ground,
        )
    )


def _force(force: Force, rng: random.Random, *, size: bool, tilt: bool) -> Force:
    return replace(
        force,
        size=_near(rng, force.size, force=True) if size else force.size,
        angle=_angle(rng, force.angle, 10, 60) if tilt else force.angle,
    )


def _tie(tie: Tie | None, rng: random.Random, hidden: bool) -> Tie | None:
    if tie is None or tie.stiffness is None:
        return tie
    stretch = tie.stretch
    if stretch:
        # Whole centimetres.
        size = max(1, round(abs(stretch) * 100 * rng.uniform(0.5, 1.8)))
        stretch = math.copysign(size / 100, stretch)
    return Tie(tie.stiffness if hidden else _near(rng, tie.stiffness), stretch, tie.natural)


def _given(given: Given | None, rng: random.Random) -> Given | None:
    if given is None or not given.value or isinstance(given.value, Letter):
        return given
    # Steps of 0.2: easy to work with, and not always a whole number.
    return replace(given, value=round(rng.randint(2, 20) * 0.2, 1))


def _journey(journey: Journey | None, rng: random.Random) -> Journey | None:
    if journey is None:
        return None

    def new(value: float | None) -> float | None:
        if not value:
            return value
        if value < 5:
            # Short times and distances to one decimal.
            return max(0.2, round(value * rng.uniform(0.6, 1.6), 1))
        return _near(rng, value)

    return replace(
        journey,
        start=new(journey.start),
        end=new(journey.end),
        distance=new(journey.distance),
        time=new(journey.time),
    )


# ----- Special situations -------------------------------------------------------------------


def _special(case: Special, rng: random.Random) -> Special:
    draw: dict[type, Callable[..., Special]] = {
        Lift: _lift,
        Carried: _carried,
        Stack: _stack,
        Knot: _knot,
        Movable: _movable,
    }
    return draw[type(case)](case, rng)


def _maybe(rng: random.Random, value: float | None, *, force: bool = False) -> float | None:
    return None if value is None else _near(rng, value, force=force)


def _pace(rng: random.Random, value: float | None) -> float | None:
    """A new acceleration in the same direction; no acceleration stays none."""
    if not value:
        return value
    return math.copysign(round(rng.randint(2, 15) * 0.2, 1), value)


def _lift(case: Lift, rng: random.Random) -> Lift:
    mass = None if case.mass is None else _near(rng, case.mass, 0.7, 1.4)
    lift_mass = _maybe(rng, case.lift_mass)
    normal, tension = case.normal, case.tension
    # Two forces that nearly balance: draw the difference, not both of them.
    if normal is not None:
        weight = (mass or rng.randint(8, 18) * 5) * case.g
        normal = _round_to(weight * (1 + rng.uniform(-0.3, 0.35)), 10)
    if tension is not None and mass is not None and lift_mass is not None:
        tension = _round_to((mass + lift_mass) * case.g * (1 + rng.uniform(-0.2, 0.25)), 100)
    return replace(
        case,
        mass=mass,
        lift_mass=lift_mass,
        acceleration=_pace(rng, case.acceleration),
        normal=normal,
        tension=tension,
    )


def _round_to(value: float, step: int) -> float:
    return float(max(1, round(value / step)) * step)


def _carried(case: Carried, rng: random.Random) -> Carried:
    static, kinetic = case.static, case.kinetic
    if static is not None:
        static, new_kinetic = _frictions(rng, static, static if kinetic is None else kinetic)
        kinetic = None if kinetic is None else new_kinetic
    acceleration = case.acceleration
    if acceleration is not None:
        # Only a cart that accelerates hard can hold a box against its front.
        acceleration = (
            float(rng.randint(10, 40))
            if case.place == "front"
            else round(rng.randint(2, 14) * 0.5, 1)
        )
    return replace(
        case,
        mass=_maybe(rng, case.mass),
        static=static,
        kinetic=kinetic,
        acceleration=acceleration,
    )


def _stack(case: Stack, rng: random.Random) -> Stack:
    assert case.static is not None and case.kinetic is not None
    static, kinetic = _frictions(rng, case.static, case.kinetic)
    if (case.floor_static, case.floor_kinetic) == (case.static, case.kinetic):
        floor = static, kinetic
    else:
        floor = _frictions(rng, case.floor_static, case.floor_kinetic)
    return replace(
        case,
        top=_near(rng, case.top),
        bottom=_near(rng, case.bottom),
        static=static,
        kinetic=kinetic,
        floor_static=floor[0],
        floor_kinetic=floor[1],
        force=_maybe(rng, case.force, force=True),
    )


def _knot(case: Knot, rng: random.Random) -> Knot:
    #: Ropes that were equally steep stay equally steep.
    turned: dict[float, float] = {}

    def turn(angle: float | None) -> float | None:
        if angle is None or angle % 90.0 == 0.0:
            return angle
        quarter = angle // 90.0
        # Measured from the horizontal, whichever side it is on.
        steep = angle % 90.0 if quarter % 2 == 0 else 90.0 - angle % 90.0
        key = round(steep, 6)
        if key not in turned:
            turned[key] = _angle(rng, steep, 15, 75)
        new = turned[key]
        return quarter * 90.0 + (new if quarter % 2 == 0 else 90.0 - new)

    pulls: list[Pull] = [
        replace(p, size=_maybe(rng, p.size, force=True), angle=turn(p.angle)) for p in case.pulls
    ]
    return replace(case, mass=_maybe(rng, case.mass), pulls=tuple(pulls))


def _movable(case: Movable, rng: random.Random) -> Movable:
    load = _near(rng, case.load)
    force = case.force
    if force is not None:
        # Half the weight holds the load, so stay near it.
        size = load * case.g / 2 * rng.uniform(0.75, 1.4)
        step = _step(size, force=True)
        force = float(f"{round(size / step) * step:.6g}")
    other = case.other
    if other is not None:
        static, kinetic = _frictions(rng, other.static, other.kinetic)
        other = replace(
            other,
            mass=_near(rng, other.mass),
            angle=_angle(rng, other.angle),
            static=static,
            kinetic=kinetic,
        )
    return replace(
        case, load=load, force=force, other=other, acceleration=_pace(rng, case.acceleration)
    )


# ----- Whether a draw is any good -----------------------------------------------------------


def _open(case: Case) -> bool:
    """Whether friction could hold everything still, and the question leaves that open."""
    if isinstance(case, Problem):
        about_motion = {"v", "s", "t", "back", "height", "W", "stops", "period", "R"}
        return (
            # With two rough blocks at rest, Newton's laws leave only a range for each friction.
            sum(bool(b.static) and not isinstance(b.static, Letter) for b in case.blocks) == 1
            and case.unknown is None
            and case.given is None
            and case.journey is None
            and case.tie is None
            and case.after is None
            and case.ground is None
            and not start_velocity(case)
            and not about_motion & set(case.find)
            and not (len(case.find) == 1 and case.find[0] == "a")
        )
    if isinstance(case, Carried):
        return case.static is not None and case.acceleration is not None
    if isinstance(case, Stack):
        return case.force is not None and not case.tied and not case.steady
    return isinstance(case, Movable) and case.other is not None and bool(case.other.static)


def _moves(solution: Solution) -> bool:
    """Whether friction gives way: something slides."""
    if isinstance(solution.case, Stack):
        return len({body.acceleration for body in solution.bodies}) > 1
    if isinstance(solution.case, Carried):
        return solution.friction is not None and not solution.friction.holds
    return any(any(body.acceleration) for body in solution.bodies)


def _runs(solution: Solution) -> tuple[int, int]:
    """How many groups move on their own, and how many ropes hang loose."""
    if not isinstance(solution.solved, Problem):
        return 1, 0
    try:
        outcome = analyse(solution.solved).outcome
    except ProblemError:
        return 0, 0
    inner = outcome.tight[1 : len(solution.solved.blocks)]
    return len(outcome.runs), sum(not tight for tight in inner)


def _sensible(case: Case, solution: Solution, before: Solution | None) -> bool:
    if before is not None and _runs(solution) != _runs(before) and _runs(solution)[1]:
        return False
    if _borderline(case, solution) or not _same_question(case, solution, before):
        return False
    return _sizes_fit(solution, before)


def _same_question(case: Case, solution: Solution, before: Solution | None) -> bool:
    """Whether everything that was asked before still has an answer, and one value for it."""
    if before is None:
        return True
    keys = {a.key for a in solution.asked}
    if not set(case.find) & {a.key for a in before.asked} <= keys:
        return False
    if _open(case):
        return True
    if keys != {a.key for a in before.asked}:
        return False
    ranges = [a for a in solution.asked if a.value is None]
    if ranges and not solution.in_letters and all(a.value is not None for a in before.asked):
        return False
    # "Find its speed after 2 s" is no question for something that has stopped by then.
    stopped = [a for a in solution.asked if a.key in ("v", "back") and not a.value]
    return not stopped or solution.in_letters


def _borderline(case: Case, solution: Solution) -> bool:
    found = solution.friction
    if found is not None and found.available and _open(case):
        return abs(found.needed / found.available - 1.0) < _BORDERLINE
    if isinstance(case, Stack) and case.force is not None and not case.tied:
        try:
            limit = _limit(case)
        except ProblemError:
            return True
        floor = case.floor_static * (case.top + case.bottom) * case.g
        near = [abs(case.force / edge - 1.0) < _BORDERLINE for edge in (limit, floor) if edge]
        return any(near)
    if isinstance(case, Movable) and case.other is not None and case.other.static:
        # The friction needed at rest, found by taking so much of it that nothing can move.
        block = replace(case.other, static=1e6, kinetic=1e6)
        held = _solved(replace(case, other=block))
        if held is None:
            return True
        arrows = {arrow.kind: arrow.size for arrow in held.bodies[0].arrows}
        most = case.other.static * arrows.get("normal", 0.0)
        return abs(arrows.get("friction", 0.0) / most - 1.0) < _BORDERLINE
    return False


def _limit(case: Stack) -> float:
    """The largest force for which the two blocks keep together."""
    solution = _solved(replace(case, force=None, find=()))
    if solution is None:
        raise ProblemError("There is no such force.")
    return next(a.value for a in solution.answers if a.key == "F" and a.value is not None)


#: The sizes an asked answer may have, by its key.
_ASKED = {
    "μ": (0.05, 0.95),
    "θ": (5.0, 85.0),
    "m": (0.2, math.inf),
    "v": (0.1, 60.0),
    "back": (0.1, 60.0),
    "s": (0.02, 2000.0),
    "x": (0.005, 1.0),
}


def _sizes_fit(solution: Solution, before: Solution | None) -> bool:
    """Accelerations below about g, and nothing too small to measure."""
    known = before.answers if before is not None else ()
    fastest = 1.2 * max((abs(a.value or 0.0) for a in known if a.key == "a"), default=0.0)
    if isinstance(solution.case, Carried):
        fastest = 40.0
    for answer in solution.answers:
        if answer.value is None:
            ends = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", answer.text)]
            narrow = bool(ends) and min(ends) < 0.2 and answer.unit in ("N", "kg")
            if narrow and answer.asked and not solution.in_letters:
                return False
            continue
        size = abs(answer.value)
        least, most = _ASKED.get(answer.key, (0.0, math.inf)) if answer.asked else (0.0, math.inf)
        if answer.key == "a":
            least, most = 0.1, max(_LARGEST_ACCELERATION, fastest)
        elif answer.unit == "N":
            least = _SMALLEST_FORCE
        # Exactly nothing is a proper answer: it stays at rest.
        nothing = size < 1e-9 and answer.key not in ("m", "μ", "θ")
        if not nothing and not least <= size <= most:
            return False
    return True


def _same_answers(solution: Solution, before: Solution | None) -> bool:
    """Whether a copied answer would still be right."""
    if before is None or solution.in_letters:
        return False
    old = [(a.key, a.value) for a in before.asked if a.value]
    new = [(a.key, a.value) for a in solution.asked if a.value]
    return any(
        one == other and math.isclose(x, y, rel_tol=0.01)
        for (one, x) in new
        for (other, y) in old
        if x is not None and y is not None
    )
