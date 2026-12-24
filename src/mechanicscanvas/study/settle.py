"""Find the value written as "?" from what is said about the motion.

"It accelerates at 2 m/s²", "it moves at constant speed" and "it is about to slip" each give
one equation along the motion. This module writes that equation, isolates the unknown and
fills it in, so that everything after it can work with an ordinary problem.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

from mechanicscanvas.domain.problem import (
    Given,
    Journey,
    Place,
    Problem,
    ProblemError,
    Slot,
    direction_name,
    forward_sign,
)
from mechanicscanvas.domain.values import Letter
from mechanicscanvas.formatting import final, fraction, number, plain, quantity
from mechanicscanvas.solver.forces import analyse, drag_symbol, force_symbols, symbol

from .algebra import Ratio, Sum, ratio, ratio_text, ratio_with_numbers, sum_text
from .equations import Equations, friction_symbol
from .goal import unit, with_value
from .solution import Answer, Step

ACCELERATION = "m/s²"
_CLOSE = 0.02


@dataclass(frozen=True, slots=True)
class Settled:
    problem: Problem
    steps: tuple[Step, ...] = ()
    answers: tuple[Answer, ...] = ()
    #: True when the unknown came out, so the forces along the motion are already dealt with.
    found: bool = False
    #: When a stretch of values keeps everything at rest: its two ends (None: no end there).
    limits: tuple[float | None, float | None] | None = None


NAMES = {
    "mass": "mass",
    "angle": "angle of the slope",
    "friction": "coefficient of friction",
    "force": "force",
    "tilt": "angle of the force",
    "drag": "resistance",
    "stiffness": "stiffness of the spring",
    "stretch": "stretch of the spring",
}
_KEYS = {
    "mass": "m",
    "angle": "θ",
    "friction": "μ",
    "force": "F",
    "tilt": "φ",
    "drag": "R",
    "stiffness": "k",
    "stretch": "x",
}


def slot_symbol(problem: Problem, slot: Slot) -> str:
    if slot.kind == "mass":
        return symbol(problem, "m", slot.block)
    if slot.kind == "friction":
        return friction_symbol(problem, slot.block)
    if slot.kind == "force":
        return force_symbols(problem, slot.block)[slot.number]
    if slot.kind == "drag":
        return drag_symbol(problem, slot.block, slot.number)
    return _KEYS[slot.kind]


def _answer(
    problem: Problem, slot: Slot, value: float | None, text: str, detail: str = ""
) -> Answer:
    name = NAMES[slot.kind]
    if slot.kind == "drag":
        name = {"braking": "braking force", "friction": "friction"}.get(
            problem.blocks[slot.block].drags[slot.number].kind, "resistance"
        )
    if len(problem.blocks) > 1 and slot.kind in ("mass", "friction", "force", "drag"):
        name += (
            f" on {problem.blocks[slot.block].name}"
            if slot.kind != "mass"
            else (f" of {problem.blocks[slot.block].name}")
        )
    return Answer(
        _KEYS[slot.kind], name, slot_symbol(problem, slot), text, value, unit(slot), detail, True
    )


# ----- Distance, speed and time -------------------------------------------------------------


def journey_acceleration(journey: Journey) -> tuple[float, tuple[str, ...]]:
    """The acceleration along the journey, and its working."""
    u, v, s, t = journey.start, journey.end, journey.distance, journey.time
    known = []
    for letter, value, of in (("u", u, "m/s"), ("v", v, "m/s"), ("s", s, "m"), ("t", t, "s")):
        if value is not None:
            known.append(f"{letter} = {quantity(value, of)}")
    lines = [f"Known: {', '.join(known)}"]
    if s is None and u is not None and v is not None and t:
        a = (v - u) / t
        above, below, rule = f"{number(v)} − {number(u)}", number(t), "v = u + a t"
        formula = fraction("v − u", "t")
    elif t is None and u is not None and v is not None and s:
        a = (v * v - u * u) / (2 * s)
        above, below = f"{number(v)}² − {number(u)}²", f"2 × {number(s)}"
        rule, formula = "v² = u² + 2 a s", fraction("v² − u²", "2 s")
    elif v is None and u is not None and s is not None and t:
        a = 2 * (s - u * t) / (t * t)
        above, below = f"2 × ({number(s)} − {number(u)} × {number(t)})", f"{number(t)}²"
        rule, formula = "s = u t + ½ a t²", fraction("2(s − u t)", "t²")
        if not u:
            above, rule, formula = f"2 × {number(s)}", "s = ½ a t²", fraction("2 s", "t²")
    elif u is None and v is not None and s is not None and t:
        a = 2 * (v * t - s) / (t * t)
        above, below = f"2 × ({number(v)} × {number(t)} − {number(s)})", f"{number(t)}²"
        rule, formula = "s = v t − ½ a t²", fraction("2(v t − s)", "t²")
    else:
        raise ProblemError("Give three of the start speed, end speed, distance and time.")
    lines.append(
        f"{rule}, so a = {formula} = {fraction(above, below)} = {quantity(a, ACCELERATION)}"
    )
    if a < 0:
        lines.append("It is negative: the acceleration points against the motion.")
    return a, tuple(lines)


# ----- The equation along the motion --------------------------------------------------------


def _label(problem: Problem, index: int) -> str:
    return "the block" if len(problem.blocks) == 1 else problem.blocks[index].name


def _ways(problem: Problem, sign: float) -> str:
    if len(problem.blocks) == 1:
        return direction_name(problem, 0, sign)
    listed = [f"{b.name} {direction_name(problem, i, sign)}" for i, b in enumerate(problem.blocks)]
    return ", ".join(listed[:-1]) + " and " + listed[-1]


@dataclass(frozen=True, slots=True)
class _Motion:
    """What the question says about the motion, as one equation."""

    #: The way everything moves or is about to move: +1 forwards, −1 backwards.
    direction: int
    #: Forward acceleration, as a number and as a symbol.
    acceleration: float
    #: Friction is at its static limit instead of sliding.
    limiting: bool
    words: str


def _described(problem: Problem, given: Given, forward: float) -> _Motion:
    sign = forward_sign(problem, given.block, given.heading)
    if given.kind == "slipping":
        words = (
            f"About to move {_ways(problem, sign)}, so friction is at its greatest, μN, and points "
            "the other way. Nothing accelerates yet, so a = 0."
        )
        return _Motion(sign, 0.0, True, words)
    if given.kind == "steady":
        words = (
            f"It moves {_ways(problem, sign)} at a constant speed, so a = 0: the forces balance "
            "although it moves."
        )
        slot = problem.unknown
        if any(b.kinetic for b in problem.blocks) or slot is not None and slot.kind == "friction":
            words += " Sliding friction points against the motion."
        elif any(b.drags for b in problem.blocks):
            words += " The resistance points against the motion."
        return _Motion(sign, 0.0, False, words)
    return _Motion(sign, forward, False, "")


def _linear(eq: Equations, motion: _Motion, name: str) -> Ratio | None:
    """Isolate the unknown, if it appears only as itself."""
    members = range(len(eq.problem.blocks))
    total = eq.total(members, motion.direction, sliding=not motion.limiting)
    if motion.acceleration:
        size = _acceleration_symbol(eq, motion)
        total = total - eq.total_mass(members) * size
    left, beside = total.split(name)
    if not beside or name in beside.symbols():
        return None
    if any(symbol_name.endswith(f" {name}") for symbol_name in total.symbols()):
        return None
    found = ratio(-left, beside)
    # Written with as few minus signs as possible.
    if all(value < 0 for _, value in found.below.terms):
        found = Ratio(-found.above, -found.below)
    turned = found.above and all(value < 0 for _, value in found.above.terms)
    if turned and any(value < 0 for _, value in found.below.terms):
        found = Ratio(-found.above, -found.below)
    return found


def _acceleration_symbol(eq: Equations, motion: _Motion) -> Sum:
    given = eq.problem.given
    if given is not None and isinstance(given.value, Letter):
        eq.samples[given.value.name] = given.value.unit
        symbolic = Sum.symbol(given.value.name).scaled(given.value.factor)
        return symbolic if motion.acceleration > 0 else -symbolic
    eq.values["a"] = abs(motion.acceleration)
    return Sum.symbol("a") if motion.acceleration > 0 else -Sum.symbol("a")


def _by_trial(problem: Problem, slot: Slot, motion: _Motion) -> float | None:
    """Unknown angles sit inside sines, so find them by narrowing down."""

    def left_over(value: float) -> float | None:
        try:
            filled = with_value(replace(problem, unknown=None), slot, value)
        except ProblemError:
            return None
        eq = Equations(filled)
        total = eq.total(range(len(filled.blocks)), motion.direction, sliding=not motion.limiting)
        mass = eq.total_mass(range(len(filled.blocks)))
        return total.value(eq.everything) - mass.value(eq.everything) * motion.acceleration

    grid = [0.05 + 89.9 * n / 900 for n in range(901)]
    points = [(x, left_over(x)) for x in grid]
    for (low, one), (high, two) in zip(points, points[1:], strict=False):
        if one is None or two is None or (one < 0) == (two < 0):
            continue
        for _ in range(80):
            middle = (low + high) / 2
            value = left_over(middle)
            if value is None:
                break
            if (value < 0) == (one < 0):
                low = middle
            else:
                high = middle
        return (low + high) / 2
    return None


def _isolate(
    problem: Problem, slot: Slot, motion: _Motion
) -> tuple[float, tuple[str, ...], str | None]:
    """The unknown's value, its working, and a formula if letters are left in it."""
    eq = Equations(problem)
    name = slot_symbol(problem, slot)
    members = range(len(problem.blocks))
    lines = [motion.words] if motion.words else []
    rough = [i for i in members if problem.blocks[i].static or slot == Slot("friction", i)]
    for index in rough:
        normal = eq.normal(index)
        label = "" if len(problem.blocks) == 1 else f"{problem.blocks[index].name}: "
        text = f"{label}{symbol(problem, 'N', index)} = {sum_text(normal)}"
        if normal.symbols() <= set(eq.values):
            text += f" = {quantity(normal.value(eq.values), 'N')}"
        lines.append(text)
    total = eq.total(members, motion.direction, sliding=not motion.limiting)
    right = "0"
    if motion.acceleration:
        size = _acceleration_symbol(eq, motion)
        right = sum_text(eq.total_mass(members) * size)
    lines.append(f"Along the motion: {_as_equation(total)} = {right}")
    found = _linear(eq, motion, name)
    if found is None:
        value = _by_trial(problem, slot, motion)
        if value is None:
            raise ProblemError(
                f"No {NAMES[slot.kind]} makes that happen with these forces. Check the direction."
            )
        simple = _slope_from_friction(problem, slot, motion, value)
        lines.append(
            simple
            or f"{name} is inside a sine and a cosine; trying values gives {name} = {final(value, '°')}"
        )
        return value, tuple(lines), None
    if not found.above or not found.below.value(eq.everything):
        raise ProblemError(
            f"{name} cancels out of every term, so it makes no difference here."
            if slot.kind == "mass"
            else f"Nothing needs {name} here: the other forces already balance."
        )
    value = found.value(eq.everything)
    formula = ratio_text(found)
    if found.symbols() & set(eq.samples):
        lines.append(f"{name} = {formula}")
        return value, tuple(lines), formula
    if abs(value) < 1e-9:
        raise ProblemError(f"Nothing needs {name} here: the other forces already give this motion.")
    if not math.isfinite(value) or value <= 0:
        raise ProblemError(
            f"That would need {name} = {plain(final(value, unit(slot)))}, which is impossible. "
            "Check the direction of the motion and the other values."
        )
    shown = quantity(value, unit(slot))
    worked = ratio_with_numbers(found, eq.values)
    middle = "" if worked == number(value) else f"{worked} = "
    lines.append(f"{name} = {formula} = {middle}{shown}")
    return value, tuple(lines), None


def _slope_from_friction(problem: Problem, slot: Slot, motion: _Motion, value: float) -> str | None:
    """On a bare rough slope the angle has a famous formula."""
    block = problem.blocks[0]
    bare = len(problem.blocks) == 1 and not block.forces and not block.drags
    if slot.kind != "angle" or not bare or motion.acceleration or problem.tie is not None:
        return None
    coefficient = block.static if motion.limiting else block.kinetic
    name = "μ" if block.static == block.kinetic else ("μs" if motion.limiting else "μk")
    return f"m and g cancel: tan θ = {name} = {number(coefficient)}, so θ = {final(value, '°')}"


def _as_equation(total: Sum) -> str:
    """The sum as written in an equation: one force after another, not factorised."""
    from .algebra import _plain_sum

    return _plain_sum(total) if total else "0"


def _fill(problem: Problem, slot: Slot, value: float) -> Problem:
    return with_value(replace(problem, unknown=None), slot, value)


def _moving_as_given(problem: Problem, motion: _Motion, journey: Journey | None) -> Problem:
    """Drop the description once it has been used, but keep the motion it describes."""
    if journey is not None:
        after = problem.after
        if journey.start:
            index = journey.block
            block = replace(problem.blocks[index], speed=journey.start, heading=journey.heading)
            blocks = tuple(
                block if n == index else replace(other, speed=0.0, heading="")
                for n, other in enumerate(problem.blocks)
            )
            problem = replace(problem, blocks=blocks)
        return replace(problem, journey=None, given=None, after=after)
    if motion.limiting or motion.acceleration:
        return replace(problem, given=None)
    return problem


def settle(problem: Problem) -> Settled:
    """Fill in the unknown value, or check the described motion if nothing is unknown."""
    steps: list[Step] = []
    answers: list[Answer] = []
    given, journey = problem.given, problem.journey
    if given is not None and given.kind == "period":
        return _from_period(problem, given.value)
    forward = 0.0
    if journey is not None:
        along, lines = journey_acceleration(journey)
        forward = along * forward_sign(problem, journey.block, journey.heading)
        steps.append(
            Step(
                "Find the acceleration from the motion",
                lines,
                (journey.block,),
                "Which three of u, v, s and t do you know? Choose the equation without the fourth.",
                "kinematics",
            )
        )
        answers.append(
            Answer(
                "a",
                "acceleration",
                "a",
                final(abs(along), ACCELERATION),
                abs(along),
                ACCELERATION,
                "slowing down" if along < 0 else "",
            )
        )
        answers.append(_fourth(journey, along))
        given = Given("acceleration", journey.block, journey.heading, along)
    elif given is not None and given.kind == "acceleration":
        forward = float(given.value) * forward_sign(problem, given.block, given.heading)
    slot = problem.unknown
    if slot is None:
        if given is None or given.kind == "rest":
            return Settled(replace(problem, given=None))
        motion = _described(problem, given, forward)
        settled = _moving_as_given(problem, motion, journey)
        _agrees(problem, settled, motion)
        return Settled(settled, tuple(steps), tuple(answers))
    if given is None or given.kind == "rest":
        return _range_at_rest(problem, slot)
    motion = _described(problem, given, forward)
    value, lines, formula = _isolate(problem, slot, motion)
    if formula is None and given.kind == "acceleration" and journey is None:
        lines = (
            f"Acceleration: {quantity(abs(forward), ACCELERATION)} {_direction(problem, given)}",
            *lines,
        )
    title = {
        "slipping": "Write the forces at the point of slipping",
        "steady": "Balance the forces at constant speed",
    }.get(given.kind, "Use Newton's second law along the motion")
    hint = {
        "slipping": "Which way does friction point just before it slips, and how large is it?",
        "steady": "What does constant speed tell you about the total force?",
    }.get(given.kind, "Write ΣF = m a along the motion. Which term is unknown?")
    steps.append(Step(title, lines, tuple(range(len(problem.blocks))), hint, "newton"))
    detail = _force_direction(problem, slot)
    text = formula if formula is not None else final(value, unit(slot))
    answers.insert(0, _answer(problem, slot, None if formula else value, text, detail))
    settled = _moving_as_given(_fill(problem, slot, value), motion, journey)
    if formula is None:
        _agrees(problem, settled, motion)
    return Settled(settled, tuple(steps), tuple(answers), True)


def _direction(problem: Problem, given: Given) -> str:
    return direction_name(problem, given.block, forward_sign(problem, given.block, given.heading))


def _force_direction(problem: Problem, slot: Slot) -> str:
    if slot.kind != "force":
        return ""
    force = problem.blocks[slot.block].forces[slot.number]
    place = problem.blocks[slot.block].place
    if force.direction == "horizontal":
        return "horizontal, towards the slope"
    if force.direction == "into":
        return "towards the wall"
    way = {Place.SLOPE: f"{force.direction} the slope", Place.FLOOR: f"to the {force.direction}"}
    return (
        way.get(place, f"{force.direction}wards")
        if force.direction in ("right", "left") or place is not Place.FLOOR
        else f"{force.direction}wards"
    )


def _agrees(problem: Problem, settled: Problem, motion: _Motion) -> None:
    """The numerical solver has to find the motion that was described."""
    result = analyse(
        settled, moving=[0 if motion.limiting else motion.direction] * len(settled.blocks)
    )
    got = result.outcome.acceleration
    size = max(abs(motion.acceleration), 1.0)
    if all(abs(a - motion.acceleration) <= _CLOSE * size for a in got):
        return
    if problem.unknown is not None:
        raise ProblemError(
            "With that value the blocks would not move together as described: a rope would have "
            "to push. Check the directions."
        )
    wanted = {True: "stay on the point of slipping", False: "move at a constant speed"}[
        motion.limiting
    ]
    if motion.acceleration:
        wanted = f"accelerate at {number(abs(motion.acceleration))} m/s²"
    raise ProblemError(
        f"With these numbers it would not {wanted}: the forces give "
        f"{number(abs(got[0]))} m/s². Put “?” for the value that is not known."
    )


def _fourth(journey: Journey, a: float) -> Answer:
    """Whichever of start speed, end speed, distance and time was not given."""
    u, v, s, t = journey.start, journey.end, journey.distance, journey.time
    if v is None and u is not None and t is not None:
        return Answer("v", "speed at the end", "v", final(u + a * t, "m/s"), u + a * t, "m/s")
    if s is None and u is not None and v is not None and t is not None:
        s = (u + v) / 2 * t
        return Answer("s", "distance covered", "s", final(s, "m"), s, "m")
    if t is None and u is not None and v is not None and s is not None:
        t = 2 * s / (u + v)
        return Answer("t", "time taken", "t", final(t, "s"), t, "s")
    assert v is not None and t is not None
    return Answer("v", "speed at the start", "u", final(v - a * t, "m/s"), v - a * t, "m/s")


def _from_period(problem: Problem, period: float) -> Settled:
    """The mass or the stiffness, from the period of a swing on a spring."""
    tie, slot = problem.tie, problem.unknown
    if tie is None or tie.stiffness is None or len(problem.blocks) != 1:
        raise ProblemError("A period belongs to one block on a spring.")
    if slot is None or slot.kind not in ("mass", "stiffness"):
        raise ProblemError(
            "Put “?” for the mass or for the stiffness k to find it from the period."
        )
    k, m = tie.stiffness, problem.blocks[0].mass
    lines = ["T = 2π √(m/k), so T² = 4π² " + fraction("m", "k")]
    if slot.kind == "mass":
        value = k * period**2 / (4 * math.pi**2)
        lines.append(
            f"m = {fraction('k T²', '4π²')} = {fraction(f'{number(k)} × {number(period)}²', '4π²')} = "
            f"{quantity(value, 'kg')}"
        )
    else:
        value = 4 * math.pi**2 * m / period**2
        lines.append(
            f"k = {fraction('4π² m', 'T²')} = {fraction(f'4π² × {number(m)}', f'{number(period)}²')} = "
            f"{quantity(value, 'N/m')}"
        )
    step = Step(
        "Use the period of the swing",
        tuple(lines),
        (0,),
        "Which formula links T, m and k?",
        "period",
    )
    answer = _answer(problem, slot, value, final(value, unit(slot)))
    return Settled(replace(_fill(problem, slot, value), given=None), (step,), (answer,), True)


# ----- Staying at rest ----------------------------------------------------------------------


def _range_at_rest(problem: Problem, slot: Slot) -> Settled:
    """Between which values does nothing move? The two ends are the two ways of slipping."""
    problem = replace(problem, given=None)
    name = slot_symbol(problem, slot)
    members = tuple(range(len(problem.blocks)))
    if any(
        isinstance(value, Letter)
        for block in problem.blocks
        for value in (block.static, block.angle)
    ):
        raise ProblemError("Say which way it is about to slip: about to slip down.")
    steps, edges = [], []
    smooth = not any(block.static for block in problem.blocks) and slot.kind not in (
        "friction",
        "drag",
    )
    for sign in (1, -1):
        motion = _Motion(
            sign,
            0.0,
            True,
            ""
            if smooth
            else _described(problem, Given("slipping", 0, _word(problem, sign)), 0.0).words,
        )
        if smooth:
            motion = _Motion(
                0, 0.0, True, "Without friction, the other forces must balance exactly: a = 0."
            )
        try:
            value, lines, formula = _isolate(problem, slot, motion)
        except ProblemError:
            continue
        if formula is not None:
            answer = _answer(problem, slot, None, formula)
            step = Step(
                "Balance the forces", lines, members, "What must the forces add up to?", "newton"
            )
            return Settled(_fill(problem, slot, value), (step,), (answer,), True)
        title = (
            "Balance the forces"
            if smooth
            else f"Take the case where it is about to move {_ways(problem, sign)}"
        )
        steps.append(
            Step(title, lines, members, "Which way does friction point in this case?", "newton")
        )
        edges.append(value)
        if smooth:
            break
    edges.sort()
    if not edges:
        return _any_value(problem, slot)
    if slot.kind == "drag" and problem.blocks[slot.block].drags[slot.number].kind == "friction":
        # The friction force itself, not its limit: at rest it is exactly what is needed.
        size = edges[0]
        steps = [replace(steps[0], title="Balance the forces at rest", lines=steps[0].lines[1:])]
        sign = 1 if analyse(_fill(problem, slot, size)).outcome.friction[slot.block] > 0 else -1
        way = direction_name(problem, slot.block, sign)
        answer = replace(_answer(problem, slot, size, final(size, "N"), way), key="f")
        return Settled(_fill(problem, slot, size), tuple(steps), (answer,), True)
    text, single, detail = _between(problem, slot, edges)
    if not smooth:
        steps.append(
            Step(
                "Say for which values it stays at rest",
                (f"It stays at rest for {name} {detail}.",),
                members,
                "Which side of each limit keeps it at rest?",
                "range",
            )
        )
    answer = _answer(problem, slot, single, text, "" if smooth else "to stay at rest")
    if single is None:
        low, high = edges
        # Not the middle, where friction may just be nothing: the picture should show it.
        sample = low + (high - low) / 4
        limits: tuple[float | None, float | None] | None = (low, high)
    else:
        sample = single
        limits = {"at l": (single, None), "at m": (None, single)}.get(text[:4])
    return Settled(_fill(problem, slot, sample), tuple(steps), (answer,), True, limits)


def _any_value(problem: Problem, slot: Slot) -> Settled:
    """No value is a limit, so either every value keeps it at rest or none does."""
    name = slot_symbol(problem, slot)
    usual = 45.0 if slot.kind in ("angle", "tilt") else 1.0
    if slot.kind == "force":
        usual = max(1.0, sum(float(b.mass) for b in problem.blocks) * problem.g)
    tried = [usual * factor for factor in (0.01, 0.1, 0.5, 1.0, 1.5, 10.0, 1e4)]
    if slot.kind in ("angle", "tilt"):
        tried = tried[:5]
    if not all(_rests(problem, slot, value) for value in tried):
        raise ProblemError(
            f"No {NAMES[slot.kind]} can hold this at rest. Check the directions of the forces."
        )
    if slot.kind == "force":
        reason = (
            f"A larger {name} pushes harder along the surface, but it also presses harder on it, and "
            f"the friction it allows, μ N, always stays larger. It never slips, however large {name} is."
        )
    elif slot.kind == "mass":
        reason = (
            f"{name} g is in the pull along the surface and in the greatest friction, μ N, so {name} "
            "cancels. It stays at rest for every mass."
        )
    else:
        reason = f"It stays at rest for every value of {name}."
    step = Step(
        "See whether any value lets it slip",
        (reason,),
        tuple(range(len(problem.blocks))),
        "What happens to the greatest friction when this value grows?",
        "range",
    )
    answer = _answer(problem, slot, None, "any value", "it always stays at rest")
    return Settled(_fill(problem, slot, usual), (step,), (answer,), True, (None, None))


def _rests(problem: Problem, slot: Slot, value: float) -> bool:
    try:
        return analyse(_fill(problem, slot, value)).at_rest
    except ProblemError:
        return False


def _word(problem: Problem, sign: int) -> str:
    from mechanicscanvas.domain.problem import heading_name

    return heading_name(problem, 0, sign)


def _between(problem: Problem, slot: Slot, edges: list[float]) -> tuple[str, float | None, str]:
    """The stretch of values between the edges where everything rests: text, value, sentence."""

    def rests(value: float) -> bool:
        return _rests(problem, slot, value)

    of = unit(slot)
    if len(edges) == 2 and not math.isclose(edges[0], edges[1], rel_tol=1e-9):
        low, high = edges
        if rests((low + high) / 2):
            text = f"{final(low, of)} to {final(high, of)}"
            return text, None, f"from {text}"
    edge = edges[-1] if not rests(edges[0] * 1.01) and not rests(edges[0] * 0.99) else edges[0]
    if rests(edge * 1.01):
        return f"at least {final(edge, of)}", edge, f"of at least {final(edge, of)}"
    if rests(edge * 0.99):
        return f"at most {final(edge, of)}", edge, f"of at most {final(edge, of)}"
    return final(edge, of), edge, f"= {final(edge, of)} exactly"
