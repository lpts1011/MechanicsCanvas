"""Worked solutions for lifts, carried boxes, stacked blocks, knots and movable pulleys."""

from __future__ import annotations

import math
from dataclasses import replace

from mechanicscanvas.domain.problem import Place, ProblemError
from mechanicscanvas.domain.special import Carried, Knot, Lift, Movable, Pull, Special, Stack
from mechanicscanvas.formatting import STYLE, final, fraction, newtons, number, quantity
from mechanicscanvas.solver.forces import Arrow, named

from .solution import Answer, Body, FrictionCheck, Solution, Step, mark_asked

ACCELERATION = "m/s²"
_TINY = 1e-9


def solve_special(case: Special) -> Solution:
    solve = {
        Lift: _lift,
        Carried: _carried,
        Stack: _stack,
        Knot: _knot,
        Movable: _movable,
    }[type(case)]
    solution: Solution = solve(case)  # type: ignore[operator]
    for body in solution.bodies:
        _check(body)
    return solution


def _check(body: Body) -> None:
    """The arrows on every body have to add up to its m a, as they do for rows of blocks."""
    mass = body.mass or 0.0
    x = sum(arrow.x for arrow in body.arrows) - mass * body.acceleration[0]
    y = sum(arrow.y for arrow in body.arrows) - mass * body.acceleration[1]
    if math.hypot(x, y) > 1e-6 * (1.0 + sum(arrow.size for arrow in body.arrows)):
        raise ProblemError(
            f"The forces on {body.name} did not add up when checked, so no answer is shown."
        )


def _step(
    title: str, lines: list[str], kind: str, hint: str, blocks: tuple[int, ...] = (0,)
) -> Step:
    return Step(title, tuple(lines), blocks, hint, kind)


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


# ----- Lifts --------------------------------------------------------------------------------


def _lift(case: Lift) -> Solution:
    g = case.g
    m, a, n = case.mass, case.acceleration, case.normal
    lines: list[str] = []
    steps: list[Step] = []
    answers: list[Answer] = []
    weight, normal = named("W"), named("N")
    if a is None and case.tension is not None and case.lift_mass is not None and m is not None:
        whole = m + case.lift_mass
        a = case.tension / whole - g
        steps.append(
            _step(
                "Take the lift and its load together",
                [
                    "The cable holds both, and they move as one:",
                    "T − (M + m) g = (M + m) a",
                    f"a = {fraction('T', 'M + m')} − g = {fraction(number(case.tension), number(whole))} − "
                    f"{number(g)} = {quantity(a, ACCELERATION)}",
                ],
                "newton",
                "Which forces act on the lift and its load as a whole? The floor force is inside.",
                (0, 1),
            )
        )
        answers.append(_acceleration_answer(a, "acceleration of the lift"))
    if m is not None and a is not None and n is None:
        n = m * (g + a)
        if n < 0:
            raise ProblemError("The lift would fall away from under its passenger.")
        lines = [
            "Take up as positive: the floor pushes up, the weight pulls down.",
            f"{normal} − m g = m a",
            f"{normal} = m (g + a) = {number(m)} × ({number(g)} {'+' if a >= 0 else '−'} "
            f"{number(abs(a))}) = {newtons(n)}",
        ]
        answers.append(
            Answer(
                "N",
                "force from the floor (the scale reading)",
                normal,
                final(n, "N"),
                n,
                "N",
                "upwards",
            )
        )
    elif m is not None and n is not None and a is None:
        a = n / m - g
        lines = [
            "Take up as positive: the floor pushes up, the weight pulls down.",
            f"{normal} − m g = m a",
            f"a = {fraction(normal, 'm')} − g = {fraction(number(n), number(m))} − {number(g)} = "
            f"{quantity(a, ACCELERATION)}",
        ]
        answers.append(_acceleration_answer(a, "acceleration of the lift"))
    elif a is not None and n is not None and m is None:
        m = n / (g + a)
        below = f"{number(g)} {'+' if a >= 0 else '−'} {number(abs(a))}"
        lines = [
            "Take up as positive: the floor pushes up, the weight pulls down.",
            f"{normal} − m g = m a",
            f"m = {fraction(normal, 'g + a')} = {fraction(number(n), below)} = {quantity(m, 'kg')}",
        ]
        answers.append(Answer("m", "mass", "m", final(m, "kg"), m, "kg"))
    if m is None or a is None or n is None:
        raise ProblemError("Give two of: the mass, the acceleration, the force from the floor.")
    if not math.isclose(n, m * (g + a), rel_tol=1e-6, abs_tol=1e-6):
        raise ProblemError("These three values do not fit together. Leave out the one to find.")
    if abs(a) <= _TINY:
        lines.append(f"The floor pushes with {normal} = {newtons(n)}, just the weight m g.")
    else:
        heavy, points = ("more", "up") if a > 0 else ("less", "down")
        lines.append(
            f"The floor pushes with {normal} = {newtons(n)}. That is {heavy} than the weight, m g = "
            f"{newtons(m * g)}, so the total force points {points}."
        )
    steps.append(
        _step(
            "Use Newton's second law for the load",
            lines,
            "newton",
            "Only two forces act on it: which? They do not balance when the lift accelerates.",
        )
    )
    body = Body(
        "load",
        quantity(m, "kg"),
        (Arrow("weight", weight, 0.0, -m * g), Arrow("normal", normal, 0.0, n)),
        0.0,
        (0.0, a),
        mass=m,
    )
    found = [body]
    tension = case.tension
    if case.lift_mass is not None:
        if tension is None:
            tension = (m + case.lift_mass) * (g + a)
            steps.append(
                _step(
                    "Find the tension in the cable",
                    [
                        "T − (M + m) g = (M + m) a",
                        f"T = (M + m)(g + a) = {number(m + case.lift_mass)} × {number(g + a)} = "
                        f"{newtons(tension)}",
                    ],
                    "tension",
                    "Take the lift and its load together.",
                    (0, 1),
                )
            )
            answers.append(
                Answer("T", "tension in the cable", "T", final(tension, "N"), tension, "N")
            )
        found.append(
            Body(
                "lift",
                quantity(case.lift_mass, "kg"),
                (
                    Arrow("weight", named("W", "lift"), 0.0, -case.lift_mass * g),
                    Arrow("normal", normal, 0.0, -n),
                    Arrow("tension", "T", 0.0, tension),
                ),
                None,
                (0.0, a),
                mass=case.lift_mass,
            )
        )
    way = "upwards" if a > _TINY else "downwards"
    headline = (
        f"The lift accelerates {way} at {final(abs(a), ACCELERATION)}; the floor pushes with {final(n, 'N')}"
        if abs(a) > _TINY
        else f"The lift does not accelerate; the floor pushes with {final(n, 'N')}"
    )
    usual = tuple(dict.fromkeys(answer.key for answer in answers))
    return Solution(
        case,
        replace(case, mass=m, acceleration=a, normal=None, tension=None),
        headline,
        tuple(mark_asked(answers, case.find, usual)),
        tuple(steps),
        tuple(found),
    )


def _acceleration_answer(a: float, name: str) -> Answer:
    way = "upwards" if a > _TINY else "downwards" if a < -_TINY else ""
    return Answer("a", name, "a", final(abs(a), ACCELERATION), abs(a), ACCELERATION, way)


# ----- Carried by friction ------------------------------------------------------------------


def _carried(case: Carried) -> Solution:
    """A box that only friction keeps on a lorry's bed or on the front of a cart."""
    g = case.g
    friction, normal, weight = named("f"), named("N"), named("W")
    front = case.place == "front"
    m = case.mass if case.mass is not None else 1.0
    a, mu = case.acceleration, case.static
    kinetic = case.kinetic if case.kinetic is not None else mu
    lines: list[str] = []
    answers: list[Answer] = []
    slides = False
    #: A lorry that brakes accelerates backwards, and so does the box on it.
    backwards = -1.0 if case.speed is not None and not front else 1.0
    if front:
        lines += [
            f"Forwards, only the push {normal} of the cart acts on the box: {normal} = m a",
            f"Up and down, friction has to carry the weight: {friction} = m g",
        ]
    else:
        lines += [
            f"Up and down, nothing accelerates: {normal} = m g",
            (
                "Along the road, friction is the only force on the box, so it is what slows it down: "
                if case.speed is not None
                else "Forwards, friction is the only force on the box, so it is what accelerates it: "
            )
            + f"{friction} = m a",
        ]
    if a is None:
        assert mu is not None
        if not mu:
            raise ProblemError("Without friction nothing can keep the box in place.")
        a = g / mu if front else mu * g
        limit = "least" if front else "greatest"
        if front:
            lines += [
                f"Friction can be at most μ {normal} = μ m a, so it needs μ m a ≥ m g",
                f"m cancels: a = {fraction('g', 'μ')} = {fraction(number(g), number(mu))} = "
                f"{quantity(a, ACCELERATION)}",
            ]
        else:
            lines += [
                f"Friction can be at most μ {normal} = μ m g, so m a ≤ μ m g",
                f"m cancels: a = μ g = {number(mu)} × {number(g)} = {quantity(a, ACCELERATION)}",
            ]
        answers.append(
            Answer(
                "a",
                f"{limit} acceleration without slipping",
                "a",
                final(a, ACCELERATION),
                a,
                ACCELERATION,
            )
        )
        headline = (
            f"It stays in place for a of at {'least' if front else 'most'} {final(a, ACCELERATION)}"
        )
    elif mu is None:
        mu = g / a if front else a / g
        lines += (
            [
                f"μ m a ≥ m g, so μ = {fraction('g', 'a')} = {fraction(number(g), number(a))} = {number(mu)}"
            ]
            if front
            else [
                f"m a ≤ μ m g, so μ = {fraction('a', 'g')} = {fraction(number(a), number(g))} = {number(mu)}"
            ]
        )
        answers.append(
            Answer(
                "μ", "least coefficient of friction", "μ", final(mu), mu, "", "to keep it in place"
            )
        )
        headline = f"It stays in place if μ is at least {final(mu)}"
    else:
        need, most = (g, mu * a) if front else (a, mu * g)
        shown = ("m g", "μ m a") if front else ("m a", "μ m g")
        slides = need > most * (1 + 1e-9)
        lines.append(
            f"Needed: {shown[0]} = m × {number(need)}. Available at most: {shown[1]} = m × {number(most)}"
        )
        if slides:
            assert kinetic is not None
            own = g - kinetic * a if front else kinetic * g
            what = "slides down" if front else "slides back on the bed"
            lines.append(
                f"That is too little, so the box {what}. Its own acceleration is "
                + (
                    f"g − μk a = {quantity(own, ACCELERATION)}, downwards along the cart"
                    if front
                    else f"μk g = {quantity(own, ACCELERATION)}, forwards, less than the lorry's"
                )
            )
            answers.append(
                Answer(
                    "a",
                    "acceleration of the box",
                    "a",
                    final(own, ACCELERATION),
                    own,
                    ACCELERATION,
                    "downwards" if front else "forwards",
                )
            )
            headline = f"The box {what}, a = {final(own, ACCELERATION)}"
        else:
            lines.append("That is enough, so the box moves along without slipping.")
            headline = "The box stays in place"
    if case.speed is not None and not front and not slides:
        stop = case.speed**2 / (2 * a)
        lines.append(
            f"From {quantity(case.speed, 'm/s')} it then stops in s = {fraction('v²', '2 a')} = "
            f"{fraction(f'{number(case.speed)}²', f'2 × {number(a)}')} = {quantity(stop, 'm')}"
        )
        headline = f"The lorry can stop in {final(stop, 'm')} without the box slipping"
        answers.append(Answer("s", "shortest stopping distance", "s", final(stop, "m"), stop, "m"))
        answers.append(
            Answer("t", "stopping time", "t", final(case.speed / a, "s"), case.speed / a, "s")
        )
    assert kinetic is not None or mu is not None
    push = m * a if front else m * g
    if slides:
        assert kinetic is not None
        rub = kinetic * push
        moved = (a, -(g - kinetic * a)) if front else (kinetic * g, 0.0)
    else:
        rub = m * g if front else m * a
        moved = (a, 0.0)
    if case.mass is not None:
        answers.append(
            Answer(
                "f",
                "friction",
                friction,
                final(rub, "N"),
                rub,
                "N",
                "upwards" if front else "forwards",
            )
        )
        answers.append(Answer("N", "normal force", normal, final(push, "N"), push, "N"))
    arrows = (
        (
            Arrow("weight", weight, 0.0, -m * g),
            Arrow("normal", normal, push, 0.0),
            Arrow("friction", friction, 0.0, rub),
        )
        if front
        else (
            Arrow("weight", weight, 0.0, -m * g),
            Arrow("normal", normal, 0.0, push),
            Arrow("friction", friction, backwards * rub, 0.0),
        )
    )
    moved = (backwards * moved[0], moved[1])
    step = _step(
        "Ask what makes the box accelerate",
        lines,
        "newton",
        "Friction is the only force that can "
        + ("hold the box up." if front else "push the box forwards. Which way does it point?"),
    )
    usual = ("a", "μ") if len(answers) and answers[0].key in ("a", "μ") else ("f",)
    if case.speed is not None:
        usual = ("s",)
    return Solution(
        case,
        replace(case, static=mu, kinetic=kinetic, acceleration=a),
        headline,
        tuple(mark_asked(answers, case.find, usual)),
        (step,),
        (
            Body(
                "box",
                quantity(m, "kg") if case.mass is not None else "m",
                arrows,
                90.0 if front else 0.0,
                moved,
                mass=m,
            ),
        ),
        friction=FrictionCheck(m * g if front else m * a, (mu or 0.0) * push, not slides),
        in_letters=case.mass is None,
    )


# ----- One block on another -----------------------------------------------------------------


def _stack(case: Stack) -> Solution:
    m, big, g = case.top, case.bottom, case.g
    assert case.static is not None and case.kinetic is not None
    hold, rub = case.static * m * g, case.kinetic * m * g
    floor_hold = case.floor_static * (m + big) * g
    floor_rub = case.floor_kinetic * (m + big) * g
    steps: list[Step] = []
    answers: list[Answer] = []
    n_top, n_bottom = m * g, (m + big) * g
    between, floor = named("f", "1"), named("f", "2")
    lines = [
        f"On the upper block: {named('N', '1')} = m g = {number(m)} × {number(g)} = {newtons(n_top)}",
        f"On the lower block, the floor carries both: {named('N', '2')} = (m + M) g = "
        f"{number(m + big)} × {number(g)} = {newtons(n_bottom)}",
    ]
    if case.kinetic == case.static:
        lines.append(
            f"Friction between the blocks is at most {between} = μ {named('N', '1')} = {newtons(hold)}"
        )
    else:
        lines.append(
            f"Friction between the blocks is at most μs {named('N', '1')} = {newtons(hold)} before it slips, "
            f"and μk {named('N', '1')} = {newtons(rub)} once it does"
        )
    if case.floor_static:
        lines.append(
            f"Friction with the floor: at most {newtons(floor_hold)} at rest and {newtons(floor_rub)} when "
            "it slides"
        )
    steps.append(
        _step(
            "Find both normal forces and the friction they allow",
            lines,
            "normal",
            "The lower block carries the upper one, so what does the floor have to hold up?",
            (0, 1),
        )
    )
    force = case.force
    tension = 0.0
    both = "newton"
    if case.tied:
        # The cord stops the upper block; the lower one is pulled out from under it.
        if force is None:
            force = rub + floor_rub
            a_bottom, on_top, on_floor = 0.0, rub, floor_rub
            text = [
                "The upper block is held, so the lower one slides under it. Friction pulls the upper "
                f"block along with {newtons(rub)}, and the cord holds it: T = {newtons(rub)}",
                "At constant speed the pull balances friction on both faces of the lower block:",
                f"F = {between} + {floor} = {number(rub)} + {number(floor_rub)} = {newtons(force)}",
            ]
            answers.append(
                Answer("F", "pull on the lower block", "F", final(force, "N"), force, "N")
            )
        elif force <= hold + floor_hold:
            a_bottom = 0.0
            on_top = max(0.0, min(hold, force - floor_hold))
            on_floor = force - on_top
            text = [f"{newtons(force)} is less than friction can hold, so nothing moves."]
        else:
            a_bottom, on_top, on_floor = (force - rub - floor_rub) / big, rub, floor_rub
            text = [
                f"The upper block is held. For the lower one: F − {between} − {floor} = M a",
                f"a = {fraction(f'{number(force)} − {number(rub)} − {number(floor_rub)}', number(big))} = "
                f"{quantity(a_bottom, ACCELERATION)}",
            ]
            answers.append(
                Answer(
                    "a",
                    "acceleration of the lower block",
                    "a",
                    final(a_bottom, ACCELERATION),
                    a_bottom,
                    ACCELERATION,
                )
            )
        a_top, tension = 0.0, on_top
        answers.insert(
            0, Answer("T", "tension in the cord", "T", final(tension, "N"), tension, "N")
        )
        steps.append(
            _step(
                "Take each block on its own",
                text,
                both,
                "Which way does friction act on the held block? On the other it is opposite.",
                (0, 1),
            )
        )
        headline = f"T = {final(tension, 'N')}, F = {final(force, 'N')}"
    else:
        if case.steady:
            force = floor_rub
            answers.append(Answer("F", "pull", "F", final(force, "N"), force, "N"))
        asked_limit = force is None
        if force is None:
            force, text = _largest(case, hold, floor_rub, floor_hold)
            steps.append(
                _step(
                    "Take the case where it is just about to slip",
                    text,
                    both,
                    "At the limit the blocks still share one acceleration. Which block sets it?",
                    (0, 1),
                )
            )
            answers.append(
                Answer(
                    "F",
                    "largest force without slipping",
                    "F",
                    final(force, "N"),
                    force,
                    "N",
                    f"on the {'upper' if case.on == 'top' else 'lower'} block",
                )
            )
        state = _slide(case, force, hold, rub, floor_hold, floor_rub)
        a_top, a_bottom, on_top, on_floor, text = state
        if not asked_limit and not case.steady:
            steps.append(
                _step(
                    "Suppose they move together",
                    text,
                    both,
                    "Find the common acceleration, then ask how much friction the pulled-along block needs.",
                    (0, 1),
                )
            )
        if math.isclose(a_top, a_bottom, abs_tol=1e-9):
            answers.append(
                Answer(
                    "a",
                    "acceleration of both blocks",
                    "a",
                    final(a_top, ACCELERATION),
                    a_top,
                    ACCELERATION,
                )
            )
            headline = (
                f"They move together, a = {final(a_top, ACCELERATION)}"
                if a_top
                else (
                    "They move together at a constant speed"
                    if case.steady
                    else "Everything stays at rest"
                )
            )
            if asked_limit:
                headline = f"The upper block does not slip up to F = {final(force, 'N')}"
        else:
            answers += [
                Answer(
                    "a",
                    "acceleration of the upper block",
                    "a_1",
                    final(a_top, ACCELERATION),
                    a_top,
                    ACCELERATION,
                ),
                Answer(
                    "a",
                    "acceleration of the lower block",
                    "a_2",
                    final(a_bottom, ACCELERATION),
                    a_bottom,
                    ACCELERATION,
                ),
            ]
            headline = (
                f"The upper block slips: {final(a_top, ACCELERATION)} above, "
                f"{final(a_bottom, ACCELERATION)} below"
            )
        answers.append(
            Answer(
                "f",
                "friction between the blocks",
                between,
                final(abs(on_top), "N"),
                abs(on_top),
                "N",
            )
        )
    on_upper = force if case.on == "top" else 0.0
    upper = [
        Arrow("weight", named("W", "1"), 0.0, -m * g),
        Arrow("normal", named("N", "1"), 0.0, n_top),
    ]
    lower = [
        Arrow("weight", named("W", "2"), 0.0, -big * g),
        Arrow("normal", named("N", "1"), 0.0, -n_top),
        Arrow("normal", named("N", "2"), 0.0, n_bottom),
    ]
    if on_upper:
        upper.append(Arrow("applied", "F", force, 0.0))
    else:
        lower.append(Arrow("applied", "F", force, 0.0))
    if abs(on_top) > _TINY:
        upper.append(Arrow("friction", between, on_top, 0.0))
        lower.append(Arrow("friction", between, -on_top, 0.0))
    if tension:
        upper.append(Arrow("tension", "T", -tension, 0.0))
    if abs(on_floor) > _TINY:
        lower.append(Arrow("friction", floor, -on_floor, 0.0))
    usual = ("T", "F") if case.tied else (("F",) if case.force is None else ("a",))
    return Solution(
        case,
        replace(case, force=force, steady=False),
        headline,
        tuple(mark_asked(answers, case.find, usual)),
        tuple(steps),
        (
            Body("upper block", quantity(m, "kg"), tuple(upper), 0.0, (a_top, 0.0), mass=m),
            Body("lower block", quantity(big, "kg"), tuple(lower), 0.0, (a_bottom, 0.0), mass=big),
        ),
    )


def _largest(
    case: Stack, hold: float, floor_rub: float, floor_hold: float
) -> tuple[float, list[str]]:
    """The largest pull for which the blocks still move as one."""
    m, big = case.top, case.bottom
    f = named("f", "1")
    if case.on == "bottom":
        a = hold / m
        force = (m + big) * a + floor_rub
        lines = [
            f"Only friction moves the upper block along, and at most {f} = {newtons(hold)}: "
            f"a = {fraction(f, 'm')} = {fraction(number(hold), number(m))} = {quantity(a, ACCELERATION)}",
            "Both blocks together: F"
            + (f" − {named('f', '2')}" if floor_rub else "")
            + f" = (m + M) a, so F = {number(m + big)} × {number(a)}"
            + (f" + {number(floor_rub)}" if floor_rub else "")
            + f" = {newtons(force)}",
        ]
        return force, lines
    if hold <= floor_hold:
        return hold, [
            f"The floor can hold the lower block against {newtons(hold)}, so it never moves. The upper "
            f"block slips when F is more than {newtons(hold)}."
        ]
    a = (hold - floor_rub) / big
    force = hold + m * a
    return force, [
        f"Only friction moves the lower block, and at most {f} = {newtons(hold)}: a = "
        f"{fraction(f'{number(hold)} − {number(floor_rub)}' if floor_rub else number(hold), number(big))} = "
        f"{quantity(a, ACCELERATION)}",
        f"For the upper block: F − {f} = m a, so F = {number(hold)} + {number(m)} × {number(a)} = "
        f"{newtons(force)}",
    ]


def _slide(
    case: Stack, force: float, hold: float, rub: float, floor_hold: float, floor_rub: float
) -> tuple[float, float, float, float, list[str]]:
    """Accelerations of both blocks, forward friction on the upper one, friction with the floor."""
    m, big = case.top, case.bottom
    f = named("f", "1")
    top = case.on == "top"
    if case.steady:
        if top and floor_rub > hold:
            raise ProblemError("The upper block would slip before the lower one moved at all.")
        return 0.0, 0.0, (-floor_rub if top else 0.0), floor_rub, []
    if force <= floor_hold and (not top or force <= hold):
        return (
            0.0,
            0.0,
            (-force if top else 0.0),
            force,
            [
                f"The floor can hold {newtons(floor_hold)}, more than the {newtons(force)} of the pull, so "
                "nothing moves."
            ],
        )
    if force > floor_hold:
        a = (force - floor_rub) / (m + big)
        inside = m * a - (force if top else 0.0)
        pulled = f"F − {named('f', '2')}" if floor_rub else "F"
        above = f"{number(force)} − {number(floor_rub)}" if floor_rub else number(force)
        lines = [
            f"Together: {pulled} = (m + M) a, so a = {fraction(above, number(m + big))} = "
            f"{quantity(a, ACCELERATION)}"
        ]
        if top:
            lines.append(
                f"Then friction has to move the lower block: {f} = F − m a = {number(force)} − {number(m)} × "
                f"{number(a)} = {newtons(abs(inside))}"
            )
        else:
            lines.append(
                f"Then friction has to move the upper block: {f} = m a = {number(m)} × {number(a)} = "
                f"{newtons(inside)}"
            )
        if abs(inside) <= hold * (1 + 1e-9):
            lines.append(
                f"{newtons(abs(inside))} ≤ {newtons(hold)}: possible, so they do move together."
            )
            return a, a, inside, floor_rub, lines
        lines.append(
            f"{newtons(abs(inside))} > {newtons(hold)}: too much, so the upper block slips."
        )
    else:
        lines = [
            f"{newtons(force)} is more than the {newtons(hold)} friction can hold, so the upper block slips."
        ]
    if top:
        a_top = (force - rub) / m
        lines.append(
            f"Upper block: a = {fraction(f'F − {f}', 'm')} = "
            f"{fraction(f'{number(force)} − {number(rub)}', number(m))} = {quantity(a_top, ACCELERATION)}"
        )
        if rub <= floor_hold:
            lines.append(
                "The friction on the lower block is less than the floor can hold, so it stays at rest."
            )
            return a_top, 0.0, -rub, rub, lines
        a_bottom = (rub - floor_rub) / big
        above = f"{number(rub)} − {number(floor_rub)}" if floor_rub else number(rub)
        lines.append(
            f"Lower block, moved by that friction: a = {fraction(above, number(big))} = "
            f"{quantity(a_bottom, ACCELERATION)}"
        )
        return a_top, a_bottom, -rub, floor_rub, lines
    a_top = rub / m
    a_bottom = (force - rub - floor_rub) / big
    above = f"{number(force)} − {number(rub)}" + (f" − {number(floor_rub)}" if floor_rub else "")
    lines += [
        f"Upper block, moved by friction alone: a = {fraction(number(rub), number(m))} = "
        f"{quantity(a_top, ACCELERATION)}",
        f"Lower block: a = {fraction(above, number(big))} = {quantity(a_bottom, ACCELERATION)}",
    ]
    return a_top, a_bottom, rub, floor_rub, lines


# ----- Forces at a point --------------------------------------------------------------------


def _symbol(pull: Pull) -> str:
    letter = pull.name[0]
    return f"{letter}_{pull.name[1:]}" if len(pull.name) > 1 and "_" not in pull.name else pull.name


def _way(angle: float) -> tuple[float, float]:
    # Exact for level and upright forces, which are the usual ones.
    fixed = {0.0: (1.0, 0.0), 90.0: (0.0, 1.0), 180.0: (-1.0, 0.0), 270.0: (0.0, -1.0)}
    turned = angle % 360.0
    return fixed.get(turned, (math.cos(math.radians(turned)), math.sin(math.radians(turned))))


def side_words(angle: float, digits: int | None = None) -> str:
    """``40° above the horizontal, to the left`` for 140°."""
    turned = angle % 360.0
    words = {0.0: "to the right", 90.0: "straight up", 180.0: "to the left", 270.0: "straight down"}
    near = next((text for at, text in words.items() if abs(turned - at) < 1e-9), None)
    if near:
        return near
    up = turned < 180.0
    left = 90.0 < turned < 270.0
    from_level = abs(180.0 - turned) if left else min(turned, 360.0 - turned)
    side = "left" if left else "right"
    return (
        f"{number(from_level, digits)}° {'above' if up else 'below'} the horizontal, to the {side}"
    )


def _full_turn(name: str, angle: float) -> Answer:
    """The direction as one angle, for questions that measure it all the way round."""
    turned = angle % 360.0
    shown = f"direction of {name}, anticlockwise from the right"
    return Answer("direction", shown, "θ", final(turned, "°"), turned, "°")


def _across(angle: float) -> tuple[str, str]:
    """How a force at this angle is split: ``cos 40°`` across and ``sin 40°`` up."""
    turned = angle % 360.0
    left = 90.0 < turned < 270.0
    from_level = abs(180.0 - turned) if left else min(turned, 360.0 - turned)
    return f"cos {number(from_level)}°", f"sin {number(from_level)}°"


def _knot(case: Knot) -> Solution:
    if case.free:
        return _resultant(case)
    g = case.g
    pulls = list(case.pulls)
    weight = case.mass * g if case.mass is not None else 0.0
    unknown = [n for n, pull in enumerate(pulls) if pull.size is None or pull.angle is None]
    known_x = sum(
        p.size * _way(p.angle)[0] for p in pulls if p.size is not None and p.angle is not None
    )
    known_y = (
        sum(p.size * _way(p.angle)[1] for p in pulls if p.size is not None and p.angle is not None)
        - weight
    )
    lines: list[str] = []
    if weight:
        lines.append(
            f"{named('W')} = m g = {number(case.mass or 0)} × {number(g)} = {newtons(weight)}, straight down"
        )
    lines.append("Nothing moves, so the forces balance across and up and down.")
    solved = list(pulls)
    if len(unknown) == 1:
        n = unknown[0]
        size = math.hypot(known_x, known_y)
        if size < _TINY:
            raise ProblemError("The known forces already balance, so nothing else is needed.")
        angle = math.degrees(math.atan2(-known_y, -known_x)) % 360.0
        solved[n] = replace(pulls[n], size=size, angle=angle)
        name = _symbol(pulls[n])
        lines += [
            _with_total(_equation(pulls, 0, weight, {n}), known_x)
            + f", so {name} needs {newtons(-known_x)} across",
            _with_total(_equation(pulls, 1, weight, {n}), known_y)
            + f", so {name} needs {newtons(-known_y)} upwards",
            f"{name} = √({number(abs(known_x))}² + {number(abs(known_y))}²) = {newtons(size)}",
        ]
        if abs(known_x) > _TINY:
            lines.append(
                f"tan θ = {fraction(number(abs(known_y)), number(abs(known_x)))}, so {name} points "
                f"{side_words(angle)}"
            )
    elif all(pulls[n].size is None and pulls[n].angle is not None for n in unknown):
        one, two = unknown
        (ax, ay), (bx, by) = _way(pulls[one].angle or 0.0), _way(pulls[two].angle or 0.0)
        area = ax * by - ay * bx
        if abs(area) < 1e-9:
            raise ProblemError(
                "These two directions lie along one line, so they cannot settle two sizes."
            )
        first = (-known_x * by + known_y * bx) / area
        second = (-ax * known_y + ay * known_x) / area
        for n, size in ((one, first), (two, second)):
            if size < -_TINY:
                raise ProblemError(
                    f"{_symbol(pulls[n])} would have to push, which a rope cannot do. Check the angles."
                    if pulls[n].kind == "rope"
                    else f"{_symbol(pulls[n])} would have to point the other way. Turn its direction round."
                )
            solved[n] = replace(pulls[n], size=max(size, 0.0))
        lines += [
            f"Across: {_equation(pulls, 0, weight, set())} = 0",
            f"Up: {_equation(pulls, 1, weight, set())} = 0",
            *_two_sizes(pulls, one, two, (ax, ay, bx, by), (known_x, known_y), (first, second)),
        ]
    else:
        solved = _size_and_angle(pulls, unknown, known_x, known_y, lines)
    answers = []
    for n in unknown:
        pull, before = solved[n], pulls[n]
        assert pull.size is not None and pull.angle is not None
        name = _symbol(pull)
        what = "tension in" if pull.kind == "rope" else "force"
        label = f"force {name}"
        if pull.kind == "rope":
            # Where the question asks for the direction, the name must not give it away.
            label = f"{what} the rope" + (
                "" if before.angle is None else f" {side_words(pull.angle)}"
            )
        key = "T" if pull.kind == "rope" else "F"
        if pull.name == "W":
            mass = pull.size / g
            answers.append(Answer("m", "mass", "m", final(mass, "kg"), mass, "kg"))
            continue
        if before.size is None:
            answers.append(
                Answer(
                    key,
                    label,
                    name,
                    final(pull.size, "N"),
                    pull.size,
                    "N",
                    "" if pull.kind == "rope" else side_words(pull.angle),
                )
            )
        if before.angle is None:
            left = 90.0 < pull.angle < 270.0
            level = abs(180.0 - pull.angle) if left else min(pull.angle, 360.0 - pull.angle)
            answers.append(
                Answer(
                    "θ",
                    f"angle of {name} from the horizontal",
                    "θ",
                    final(level, "°"),
                    level,
                    "°",
                    side_words(pull.angle),
                )
            )
            if pull.kind != "rope":
                answers.append(_full_turn(name, pull.angle))
            else:
                upright = abs(90.0 - level)
                answers.append(
                    Answer(
                        "θ",
                        f"angle of {name} from the vertical",
                        "θ",
                        final(upright, "°"),
                        upright,
                        "°",
                    )
                )
            for other in solved:
                if other is pull or other.angle is None or pull.kind == "rope":
                    continue
                turn = abs((pull.angle - other.angle + 180.0) % 360.0 - 180.0)
                answers.append(
                    Answer(
                        "between",
                        f"angle between {name} and {_symbol(other)}",
                        "θ",
                        final(turn, "°"),
                        turn,
                        "°",
                    )
                )
    arrows = [Arrow("weight", named("W"), 0.0, -weight)] if weight else []
    for pull in solved:
        assert pull.size is not None and pull.angle is not None
        x, y = _way(pull.angle)
        kind = "tension" if pull.kind == "rope" else ("weight" if pull.name == "W" else "applied")
        arrows.append(Arrow(kind, _symbol(pull), pull.size * x, pull.size * y))
    usual = tuple(dict.fromkeys(a.key for a in answers if a.key not in ("between", "direction")))
    found = []
    for before, pull in zip(case.pulls, solved, strict=True):
        if before.size is None and pull.name != "W":
            found.append(f"{_symbol(pull)} = {final(pull.size or 0.0, 'N')}")
            if before.angle is None:
                found[-1] += f", pointing {side_words(pull.angle or 0.0, STYLE.figures)}"
        elif before.angle is None:
            found.append(f"{_symbol(pull)} points {side_words(pull.angle or 0.0, STYLE.figures)}")
        elif before.size is None:
            found += [f"{a.symbol} = {a.text}" for a in answers if a.key == "m"]
    return Solution(
        case,
        replace(case, pulls=tuple(solved)),
        "The forces balance: " + (", " if len(found) < 3 else "; ").join(found),
        tuple(mark_asked(answers, case.find, usual)),
        (
            _step(
                "Resolve across and up",
                lines,
                "newton",
                "Split every slanted force into a level part (cos) and an upright part (sin).",
            ),
        ),
        (
            Body(
                "point",
                quantity(case.mass, "kg") if case.mass is not None else "",
                tuple(arrows),
                None,
                shape="point",
            ),
        ),
    )


def _resultant(case: Knot) -> Solution:
    """Add forces that need not balance, and find the acceleration they give."""
    pulls = list(case.pulls)
    parts = [(p.size or 0.0, _way(p.angle or 0.0)) for p in pulls]
    x = sum(size * way[0] for size, way in parts)
    y = sum(size * way[1] for size, way in parts)
    size = math.hypot(x, y)
    if size < 1e-9 * sum(s for s, _ in parts):
        raise ProblemError("These forces balance, so their resultant is 0.")
    angle = math.degrees(math.atan2(y, x)) % 360.0
    left = 90.0 < angle < 270.0
    level = abs(180.0 - angle) if left else min(angle, 360.0 - angle)
    lines = [
        f"Across: {_with_total(_equation(pulls, 0, 0.0, set()), x)}",
        f"Up: {_with_total(_equation(pulls, 1, 0.0, set()), y)}",
        f"R = √({number(abs(x))}² + {number(abs(y))}²) = {newtons(size)}",
    ]
    if abs(x) > 1e-9 * size and abs(y) > 1e-9 * size:
        lines.append(
            f"tan θ = {fraction(number(abs(y)), number(abs(x)))}, so θ = {number(level)}°: R points "
            f"{side_words(angle)}"
        )
    answers = [
        Answer("F", "resultant force", "R", final(size, "N"), size, "N", side_words(angle)),
        Answer(
            "θ",
            "angle of the resultant from the horizontal axis",
            "θ",
            final(level, "°"),
            level,
            "°",
        ),
    ]
    answers.append(_full_turn("R", angle))
    way = (x, y)
    words = side_words(angle, STYLE.figures)
    headline = f"The resultant is {final(size, 'N')}, {words}"
    if case.mass is not None:
        a = size / case.mass
        lines.append(
            f"a = {fraction('R', 'm')} = {fraction(number(size), number(case.mass))} = {quantity(a, ACCELERATION)}"
        )
        answers.insert(
            0,
            Answer(
                "a", "acceleration", "a", final(a, ACCELERATION), a, ACCELERATION, side_words(angle)
            ),
        )
        way = (x / case.mass, y / case.mass)
        if "a" in case.find or not case.find:
            headline = f"It accelerates at {final(a, ACCELERATION)}, {words}"
    for pull, (_, _way_of) in zip(pulls, parts, strict=True):
        turn = abs((angle - (pull.angle or 0.0) + 180.0) % 360.0 - 180.0)
        answers.append(
            Answer(
                "between", f"angle between R and {_symbol(pull)}", "θ", final(turn, "°"), turn, "°"
            )
        )
    arrows = [
        Arrow("applied", _symbol(pull), force * w[0], force * w[1])
        for pull, (force, w) in zip(pulls, parts, strict=True)
    ]
    return Solution(
        case,
        case,
        headline,
        tuple(
            mark_asked(answers, case.find, ("a", "F", "θ") if case.mass is not None else ("F", "θ"))
        ),
        (
            _step(
                "Add the forces in two directions",
                lines,
                "newton",
                "Split every slanted force into a part across (cos) and a part up (sin), then add each kind.",
            ),
        ),
        (
            Body(
                "point",
                quantity(case.mass, "kg") if case.mass is not None else "",
                tuple(arrows),
                None,
                way,
                shape="point",
                mass=case.mass if case.mass is not None else 1.0,
            ),
        ),
    )


def _with_total(parts: str, total: float) -> str:
    """``8 − 3 = 5 N``, or just ``8 N`` when there is nothing to add."""
    shown = newtons(total)
    return shown if f"{parts} N" == shown else f"{parts} = {shown}"


def _equation(pulls: list[Pull], part: int, weight: float, without: set[int]) -> str:
    """The level (0) or upright (1) parts of the forces, written with symbols."""
    text = ""
    for n, pull in enumerate(pulls):
        if n in without:
            continue
        size = _symbol(pull) if pull.size is None else number(pull.size)
        if pull.angle is None:
            value, shown = 1.0, f"{size} {('cos θ', 'sin θ')[part]}"
        else:
            value = _way(pull.angle)[part]
            if abs(value) < 1e-12:
                continue
            shown = size if abs(abs(value) - 1.0) < 1e-12 else f"{size} {_across(pull.angle)[part]}"
        if text:
            text += " − " if value < 0 else " + "
        elif value < 0:
            text = "−"
        text += shown
    if part and weight:
        text += f" − {number(weight)}" if text else f"−{number(weight)}"
    return text or "0"


def _two_sizes(
    pulls: list[Pull],
    one: int,
    two: int,
    ways: tuple[float, float, float, float],
    known: tuple[float, float],
    sizes: tuple[float, float],
) -> list[str]:
    """Solve the two balance equations the way one does by hand."""
    ax, ay, bx, by = ways
    a, b = _symbol(pulls[one]), _symbol(pulls[two])
    first, second = sizes
    # One of the two is level or upright: the other equation gives the slanted one at once.
    for (name, x, y, size), (other, other_size), part in (
        ((a, ax, ay, first), (b, second), 1),
        ((b, bx, by, second), (a, first), 1),
        ((a, ax, ay, first), (b, second), 0),
        ((b, bx, by, second), (a, first), 0),
    ):
        beside = (bx, by) if name == a else (ax, ay)
        if abs(beside[part]) < 1e-12 and abs((x, y)[part]) > 1e-12:
            order = ("second", "first") if part else ("first", "second")
            return [
                f"The {order[0]} has only {name} in it: {name} = "
                f"{fraction(number(abs(known[part])), number(abs((x, y)[part])))} = {newtons(size)}",
                f"Then the {order[1]} gives {other} = {newtons(other_size)}",
            ]
    if abs(known[0]) < _TINY and abs(ax) > 1e-12 and abs(bx) > 1e-12:
        share = -ax / bx
        return [
            f"From the first: {b} = {number(share)} {a}"
            if abs(share - 1) > 1e-9
            else f"From the first: {b} = {a}",
            f"In the second: {a} × ({number(ay)} + {number(share)} × {number(by)}) = {number(-known[1])}, so "
            f"{a} = {newtons(first)}",
            f"Then {b} = {newtons(second)}",
        ]
    return [f"Solving the two equations: {a} = {newtons(first)} and {b} = {newtons(second)}"]


def _size_and_angle(
    pulls: list[Pull], unknown: list[int], known_x: float, known_y: float, lines: list[str]
) -> list[Pull]:
    """One force has a known direction, another a known size: the triangle settles the rest."""
    sized = next((n for n in unknown if pulls[n].size is None), None)
    turned = next((n for n in unknown if pulls[n].angle is None), None)
    if sized is None or turned is None:
        raise ProblemError(
            "Two unknown angles are more than this app can settle. Give one of them."
        )
    x, y = _way(pulls[sized].angle or 0.0)
    length = pulls[turned].size or 0.0
    # |known + s (x, y)| = length
    along = known_x * x + known_y * y
    rest = known_x**2 + known_y**2 - length**2
    inside = along**2 - rest
    if inside < 0:
        raise ProblemError("No size and angle can balance these forces. Check the numbers.")
    size = max(-along + math.sqrt(inside), -along - math.sqrt(inside))
    if size <= 0:
        raise ProblemError("No size and angle can balance these forces. Check the numbers.")
    angle = math.degrees(math.atan2(-(known_y + size * y), -(known_x + size * x))) % 360.0
    solved = list(pulls)
    solved[sized] = replace(pulls[sized], size=size)
    solved[turned] = replace(pulls[turned], angle=angle)
    a, b = _symbol(pulls[sized]), _symbol(pulls[turned])
    lines += [
        f"{b} has to balance everything else, so its square is the sum of the squares of their level and "
        "upright parts.",
        f"That gives {a} = {newtons(size)}, and {b} points {side_words(angle)}",
    ]
    return solved


# ----- Movable pulley -----------------------------------------------------------------------


def _movable(case: Movable) -> Solution:
    g, load = case.g, case.load
    weight, tension_name = named("W"), "T"
    steps: list[Step] = []
    answers: list[Answer] = []
    first = [
        "The pulley is light and one rope runs round it, so the same tension T pulls up on both sides:",
        f"2 T − {weight} = m a, with {weight} = m g = {number(load)} × {number(g)} = {newtons(load * g)}",
    ]
    if case.other is None:
        a, force = case.acceleration, case.force
        if a is None:
            assert force is not None
            a = 2 * force / load - g
            first.append(
                f"a = {fraction('2 F', 'm')} − g = {fraction(f'2 × {number(force)}', number(load))} − "
                f"{number(g)} = {quantity(a, ACCELERATION)}"
            )
            answers.append(_acceleration_answer(a, "acceleration of the load"))
        else:
            made = load * (g + a) / 2
            if force is not None and not math.isclose(force, made, rel_tol=1e-3):
                raise ProblemError(
                    "That force and that acceleration do not fit together. Leave one out."
                )
            force = made
            above = (
                f"{number(load)} × {number(g)}"
                if not a
                else (f"{number(load)} × ({number(g)} {'+' if a > 0 else '−'} {number(abs(a))})")
            )
            if not a:
                first.append("At a constant speed (or at rest) a = 0.")
            first.append(
                f"F = T = {fraction('m g' if not a else 'm (g + a)', '2')} = {fraction(above, '2')} = "
                f"{newtons(force)}"
            )
            answers.append(Answer("F", "force on the free end", "F", final(force, "N"), force, "N"))
        first.append(
            "The free end moves twice as far as the load, which is the price of the smaller force."
        )
        steps.append(
            _step(
                "Write the forces on the load",
                first,
                "newton",
                "How many parts of the rope hold the pulley up?",
            )
        )
        if a > _TINY:
            headline = f"The load rises with a = {final(a, ACCELERATION)}"
        elif a < -_TINY:
            headline = f"The load sinks with a = {final(-a, ACCELERATION)}"
        else:
            headline = f"F = {final(force, 'N')} holds the load or lifts it at a constant speed"
        body = _load_body(load, g, force, a)
        return Solution(
            case,
            replace(case, force=force, acceleration=None),
            headline,
            tuple(mark_asked(answers, case.find, tuple(x.key for x in answers))),
            tuple(steps),
            (body,),
        )
    block = case.other
    m = float(block.mass)
    turn = math.radians(float(block.angle)) if block.place is Place.SLOPE else 0.0
    if block.place is Place.HANGING:
        pull, press = m * g, 0.0
        way, back = "downwards", "upwards"
    elif block.place is Place.SLOPE:
        pull, press = m * g * math.sin(turn), m * g * math.cos(turn)
        way, back = "down the slope", "up the slope"
    else:
        pull, press = 0.0, m * g
        way, back = "away from the pulley", "towards the pulley"
    hold, rub = float(block.static) * press, float(block.kinetic) * press
    drive = pull - load * g / 2
    steps.append(
        _step(
            "See how the two motions are linked",
            [
                "Two parts of the rope hold the load, so the load moves half as far as the block, with half "
                "its acceleration: the block has 2a when the load has a.",
                "The tension T is the same all along the rope.",
            ],
            "positive",
            f"If {block.name} moves 2 m, how much rope is left for each side of the movable pulley?",
            (0, 1),
        )
    )
    if case.acceleration is not None:
        raise ProblemError(
            "With a block on the other end, leave the acceleration out: it is worked out."
        )
    if abs(drive) <= hold * (1 + 1e-9) + _TINY:
        a, tension, friction = 0.0, load * g / 2, -drive
        lines = [
            f"At rest the rope carries T = {fraction('m g', '2')} = {newtons(tension)}",
            f"{block.name} would need {newtons(abs(drive))} of friction, and there is up to {newtons(hold)}, so "
            "everything stays at rest."
            if hold
            else f"That is just what {block.name} needs to stay where it is, so nothing moves.",
        ]
    else:
        sign = 1.0 if drive > 0 else -1.0
        # Positive here: the load rises and the block moves away.
        a = (drive - sign * rub) / (2 * m + load / 2)
        tension, friction = load * (g + a) / 2, -sign * rub
        if tension < 0:
            raise ProblemError("The rope would go slack here, which this app does not follow.")
        size, up = abs(a), a > 0
        moved = way if up else back
        rubs = f" − {named('f')}" if rub else ""
        # Twice the block's equation is added to the load's, so that T drops out.
        own = f"2 {_block_pull(block.place)}" if pull else ""
        plus = [("M g", load * g)] if not up else [(own, 2 * pull)]
        less = [("M g", load * g)] if up else [(own, 2 * pull)] if pull else []
        less += [(f"2 {named('f')}", 2 * rub)] if rub else []
        above = " − ".join(name for name, _ in plus + less)
        sizes = " − ".join(number(value) for _, value in plus + less)
        lines = [
            f"The load {'rises' if up else 'sinks'} and {block.name} moves {moved}.",
            f"Load, mass M: {'2 T − M g = M a' if up else 'M g − 2 T = M a'}",
            f"{block.name}, mass m: "
            + (
                f"{_block_pull(block.place)} − T{rubs} = m (2 a)"
                if up
                else f"T{' − ' + _block_pull(block.place) if pull else ''}{rubs} = m (2 a)"
            ),
        ]
        if rub:
            lines.append(
                f"{named('f')} = μ {named('N')} = {number(block.kinetic)} × {number(press)} = {newtons(rub)}"
            )
        lines += [
            "Take T from the second equation, put it in the first and collect a:",
            f"a = {fraction(above, 'M + 4 m')} = {fraction(sizes, f'{number(load)} + 4 × {number(m)}')} = "
            f"{quantity(size, ACCELERATION)}",
            f"{block.name} has twice that: {quantity(2 * size, ACCELERATION)}",
            f"T = {newtons(tension)}",
        ]
    steps.append(
        _step(
            "Use Newton's second law for each",
            lines,
            "newton",
            "Write one equation for the load (two ropes) and one for the block (one rope).",
            (0, 1),
        )
    )
    answers = [
        _acceleration_answer(a, "acceleration of the load"),
        Answer(
            "a",
            f"acceleration of {block.name}",
            f"a_{block.name}",
            final(2 * abs(a), ACCELERATION),
            2 * abs(a),
            ACCELERATION,
            way if a > 0 else back if a < 0 else "",
        ),
        Answer("T", "tension", tension_name, final(tension, "N"), tension, "N"),
    ]
    headline = "Everything stays at rest"
    if a:
        headline = (
            f"The load {'rises' if a > 0 else 'sinks'} with {final(abs(a), ACCELERATION)}; {block.name} moves "
            f"with {final(2 * abs(a), ACCELERATION)}"
        )
    return Solution(
        case,
        case,
        headline,
        tuple(mark_asked(answers, case.find, ("a", "T"))),
        tuple(steps),
        (_other_body(case, tension, friction, press, 2 * a), _load_body(load, g, tension, a)),
    )


def _block_pull(place: Place) -> str:
    return {Place.HANGING: "m g", Place.SLOPE: "m g sin θ"}.get(place, "0")


def _load_body(load: float, g: float, tension: float, a: float) -> Body:
    return Body(
        "load",
        quantity(load, "kg"),
        (
            Arrow("weight", named("W"), 0.0, -load * g),
            Arrow("tension", "T", 0.0, tension),
            Arrow("tension", "T", 0.0, tension),
        ),
        None,
        (0.0, a),
        mass=load,
    )


def _other_body(case: Movable, tension: float, friction: float, press: float, a: float) -> Body:
    """The block on the other end. It stands to the left, with its rope leading to the right."""
    block = case.other
    assert block is not None
    m = float(block.mass)
    arrows = [Arrow("weight", named("W", block.name), 0.0, -m * case.g)]
    if block.place is Place.HANGING:
        arrows.append(Arrow("tension", "T", 0.0, tension))
        return Body(block.name, quantity(m, "kg"), tuple(arrows), None, (0.0, -a), mass=m)
    tilt = float(block.angle) if block.place is Place.SLOPE else 0.0
    ux, uy = _way(tilt)
    arrows.append(Arrow("normal", named("N", block.name), -press * uy, press * ux))
    arrows.append(Arrow("tension", "T", tension * ux, tension * uy))
    if abs(friction) > _TINY:
        # ``friction`` counts away from the pulley as positive.
        arrows.append(Arrow("friction", named("f", block.name), -friction * ux, -friction * uy))
    return Body(block.name, quantity(m, "kg"), tuple(arrows), tilt, (-a * ux, -a * uy), mass=m)
