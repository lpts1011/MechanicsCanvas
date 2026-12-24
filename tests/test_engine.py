"""The engine on whole problems: known answers, unknown values, letters and special cases."""

from __future__ import annotations

import json
import math
import random
import re
from dataclasses import replace

import pytest
from corpus import DATA, missing_answers, questions
from problems import random_problem
from test_solver import accelerations_by_impulses

from mechanicscanvas import api
from mechanicscanvas.domain.problem import (
    Drag,
    Given,
    Place,
    Problem,
    ProblemError,
    Slot,
    check,
    heading_name,
)
from mechanicscanvas.domain.special import Carried, Knot, Lift, Movable, Stack
from mechanicscanvas.examples import EXAMPLES
from mechanicscanvas.formatting import STYLE, final, fraction, number, plain
from mechanicscanvas.solver.chain import ROPE, TOUCH, Chain
from mechanicscanvas.solver.chain import solve as solve_chain
from mechanicscanvas.solver.forces import analyse, symbol
from mechanicscanvas.study.boxes import boxes
from mechanicscanvas.study.describe import describe
from mechanicscanvas.study.goal import Wanted, find_value, slots, with_value
from mechanicscanvas.study.notation import WordsError, parse, write
from mechanicscanvas.study.settle import settle
from mechanicscanvas.study.solution import Solution
from mechanicscanvas.study.worked import solve

NOTATIONS = json.loads((DATA / "notations.json").read_text("utf-8"))
QUESTIONS = {str(q["id"]): q for q in questions()}
#: Questions with several parts, of which the notation holds one.
ONE_PART = {"4": {"f_a"}, "16": {"a"}, "26": {"mus"}}


def said(solution: Solution) -> str:
    lines = [solution.headline, *(x for s in solution.steps for x in (s.title, *s.lines))]
    return plain("\n".join(lines))


def value(text: str, key: str) -> float:
    found = next(a for a in solve(parse(text)).answers if a.key == key)
    assert found.value is not None
    return found.value


@pytest.mark.parametrize("number_of", sorted(NOTATIONS, key=int))
def test_known_answers(number_of: str) -> None:
    question = QUESTIONS[number_of]
    case = parse(NOTATIONS[number_of])
    assert parse(write(case)) == case
    wanted = {k: v for k, v in question["ans"].items() if k not in ONE_PART.get(number_of, ())}
    solution = solve(case)
    assert missing_answers({"ans": wanted}, solution) == []
    assert solution.asked


# ----- Rows with contact and rods ------------------------------------------------------------


def _mixed(rng: random.Random) -> Problem:
    """A random row in which some ropes are replaced by contact or rods."""
    while True:
        problem = random_problem(rng, ties=False)
        joints = tuple(
            rng.choice(["rope", "touch", "rod"]) if joint == "rope" else joint
            for joint in problem.joints
        )
        blocks = tuple(
            replace(b, kinetic=b.static, drags=(Drag(float(rng.randint(1, 20))),))
            if rng.random() < 0.3
            else replace(b, kinetic=b.static)
            for b in problem.blocks
        )
        try:
            return check(replace(problem, joints=joints, blocks=blocks))
        except ProblemError:
            continue


def _by_impulses(chain: Chain) -> list[float]:
    """The independent method of test_solver, for links of every kind."""
    if not chain.joints or all(joint == ROPE for joint in chain.joints):
        return accelerations_by_impulses(chain)
    count = chain.count
    rub, pull = [0.0] * count, [0.0] * (count + 1)

    def a(i: int) -> float:
        return (chain.drive[i] + rub[i] + pull[i + 1] - pull[i]) / chain.mass[i]

    for _ in range(100_000):
        change = 0.0
        for i in range(count):
            new = min(max(rub[i] - chain.mass[i] * a(i), -chain.grip[i]), chain.grip[i])
            change, rub[i] = max(change, abs(new - rub[i])), new
        for link in range(1, count):
            give = 1 / chain.mass[link] + 1 / chain.mass[link - 1]
            new = pull[link] + (a(link) - a(link - 1)) / give
            if chain.tie(link) == ROPE:
                new = max(0.0, new)
            elif chain.tie(link) == TOUCH:
                new = min(0.0, new)
            change, pull[link] = max(change, abs(new - pull[link])), new
        if change < 1e-12:
            break
    return [a(i) for i in range(count)]


def test_contact_and_rods_agree_with_an_independent_method() -> None:
    rng = random.Random(31)
    seen = {"touch": 0, "rod": 0, "apart": 0}
    for _ in range(300):
        problem = _mixed(rng)
        try:
            result = analyse(problem)
        except ProblemError as error:
            assert "lifts" in str(error)
            continue
        expected = _by_impulses(result.chain)
        assert result.outcome.acceleration == pytest.approx(expected, abs=1e-6), write(problem)
        for joint, tight in zip(problem.joints, result.outcome.tight[1:-1], strict=True):
            seen["rod"] += joint == "rod"
            seen["touch"] += joint == "touch"
            seen["apart"] += joint == "touch" and not tight
    assert min(seen.values()) > 15


def test_constant_speed_is_exactly_that() -> None:
    """Rounding used to turn F = μmg into "slowing down at 0 m/s²" for 10^16 seconds."""
    for mass in (0.7, 1.0, 3.0, 5.5, 13.0):
        for mu in (0.1, 0.2, 0.35, 0.7):
            force = mu * mass * 9.8
            text = f"{mass} kg on floor, μ = {mu}, F = {force!r} N right, v = 3 m/s right"
            solution = solve(parse(text))
            assert "constant speed" in solution.headline, text
            assert "slow" not in said(solution)


# ----- Unknown values ------------------------------------------------------------------------


def test_a_hidden_value_is_found_again() -> None:
    """Take a problem, note how it moves, hide one value, and get it back."""
    rng = random.Random(8)
    kinds: dict[str, int] = {}
    tries = 0
    while tries < 500:
        tries += 1
        problem = random_problem(rng, ties=False)
        problem = replace(
            problem, blocks=tuple(replace(b, kinetic=b.static) for b in problem.blocks)
        )
        try:
            result = analyse(problem)
        except ProblemError:
            continue
        a = result.outcome.acceleration[0]
        if len(result.outcome.runs) != 1 or abs(a) < 0.05:
            continue
        slot = rng.choice(slots(problem))
        if slot.kind in ("angle", "tilt"):
            continue  # An angle can have two answers.
        hidden = replace(
            problem,
            unknown=slot,
            given=Given("acceleration", 0, heading_name(problem, 0, a), abs(a)),
        )
        try:
            solution = solve(hidden)
        except ProblemError as error:
            # The mass of a lone block cancels, and friction of 0 has nothing to find.
            assert (
                "cancels" in str(error)
                or "impossible" in str(error)
                or "Nothing needs" in str(error)
                or "makes that happen" in str(error)
            ), (write(hidden), str(error))
            continue
        found = solution.answers[0].value
        assert found is not None
        again = analyse(with_value(problem, slot, found)).outcome.acceleration[0]
        assert again == pytest.approx(a, rel=1e-6), write(hidden)
        kinds[slot.kind] = kinds.get(slot.kind, 0) + 1
    assert kinds["mass"] > 20 and kinds["friction"] > 5 and kinds["force"] > 5


@pytest.mark.parametrize(
    ("text", "low", "high"),
    [
        ("8 kg on slope 40°, μ = 0.3, F = ? N up", 32.377, 68.412),
        ("6 kg on slope 25°, μ = 0.3 — rope over pulley — ? kg hanging", 0.90436, 4.1671),
    ],
)
def test_the_range_that_keeps_it_still(text: str, low: float, high: float) -> None:
    answer = solve(parse(text)).answers[0]
    ends = [float(x) for x in re.findall(r"\d+\.\d+", answer.text)]
    assert ends == pytest.approx([low, high], rel=5e-3)


def test_a_single_balance_point_is_found() -> None:
    """A search on a grid used to say that nothing could hold these still."""
    for text, slot, expected in (
        ("85 kg hanging, F = 500 N up", ("force", 0), 833.0),
        ("5 kg on slope 30° — rope over pulley — 3 kg hanging", ("mass", 1), 2.5),
        ("2 kg hanging — rope over pulley — 3 kg hanging", ("mass", 0), 3.0),
        ("2 kg on floor, F = 100 N right", ("friction", 0), 100 / 19.6),
    ):
        problem = parse(text)
        assert isinstance(problem, Problem)
        where = next(s for s in slots(problem) if (s.kind, s.block) == slot)
        found = find_value(problem, where, Wanted("rest"))
        assert found.values[0].value == pytest.approx(expected), text


def test_a_mass_that_does_not_matter_is_said_to_cancel() -> None:
    problem = parse("2 kg on slope 30°")
    assert isinstance(problem, Problem)
    found = find_value(problem, slots(problem)[0], Wanted("acceleration"), 4.9)
    assert found.values == () and "cancels" in found.text


def test_descriptions_that_cannot_be_true_are_refused() -> None:
    for text in (
        "5 kg on floor, F = 20 N right, a = 1 m/s² right",
        "5 kg on slope 30°, μ = 0.2, constant speed down",
        "5 kg on floor, μ = ?, F = 20 N right, a = 9 m/s² right",
    ):
        with pytest.raises(ProblemError):
            solve(parse(text))


# ----- Letters -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "key", "formula"),
    [
        ("m on slope θ, μ = μ; find a", "a", "g(sin θ − μ cos θ)"),
        ("m₁ hanging — rope over pulley — m₂ hanging", "a", "g(m₂ − m₁)/(m₁ + m₂)"),
        ("m₁ hanging — rope over pulley — m₂ hanging", "T", "2m₁ m₂ g/(m₁ + m₂)"),
        ("M on floor — rope over pulley — m hanging", "a", "m g/(M + m)"),
        ("m on floor, F = F right — touching — 2m on floor", "C", "2F/3"),
        ("m on slope θ, μ = ?, about to slip down", "μ", "sin θ/cos θ"),
    ],
)
def test_formulas(text: str, key: str, formula: str) -> None:
    answer = next(a for a in solve(parse(text)).answers if a.key == key)
    assert plain(answer.text) == formula


def test_a_mass_left_out_still_gives_numbers() -> None:
    assert value("m on slope 22°, μ = 0.1", "a") == pytest.approx(2.7625, rel=1e-4)
    text = said(solve(parse("m on slope 30°, μ = 0.2, v = 6 m/s up")))
    assert "2.728 m" in text and "4.18 m/s" in text
    assert not re.search(r"\d N\b", text), "no force can be given in newtons without a mass"


# ----- Special situations --------------------------------------------------------------------


def test_every_example_is_solved_and_written_back() -> None:
    for example in EXAMPLES:
        case = parse(example.text)
        assert write(case) == example.text
        solution = solve(case)
        assert solution.asked and solution.steps and solution.bodies, example.title
        for step in solution.steps:
            for line in step.lines:
                assert "nan" not in line and "inf" not in line and "= -" not in line


def test_stacked_blocks_obey_the_friction_between_them() -> None:
    rng = random.Random(2)
    slipped = 0
    for _ in range(300):
        static = round(rng.uniform(0.1, 0.8), 2)
        case = Stack(
            top=rng.randint(1, 9),
            bottom=rng.randint(1, 9),
            static=static,
            kinetic=round(static * rng.uniform(0.5, 1), 2),
            floor_static=(floor := rng.choice([0.0, 0.1, 0.3])),
            floor_kinetic=floor,
            force=float(rng.randint(1, 120)),
            on=rng.choice(["top", "bottom"]),
        )
        assert parse(write(case)) == case
        solution = solve(case)  # adds up both free-body diagrams itself
        upper, lower = solution.bodies
        rub = sum(a.x for a in upper.arrows if a.kind == "friction")
        apart = abs(upper.acceleration[0] - lower.acceleration[0]) > 1e-9
        assert abs(rub) <= static * case.top * 9.8 + 1e-6
        if apart:
            slipped += 1
            # Sliding friction pushes the slower block on and holds the faster one back.
            faster = upper.acceleration[0] - lower.acceleration[0]
            assert rub * faster < 0
            assert abs(rub) == pytest.approx(case.kinetic * case.top * 9.8)
    assert 40 < slipped < 260


def test_a_knot_balances_for_any_two_ropes() -> None:
    rng = random.Random(4)
    for _ in range(100):
        left, right = rng.randint(5, 85), rng.randint(5, 85)
        case = parse(f"{rng.randint(1, 30)} kg held, rope {left}° left, rope {right}° right")
        assert isinstance(case, Knot)
        assert all(a.value > 0 for a in solve(case).answers if a.value is not None)
    with pytest.raises(ProblemError, match="cannot do"):
        solve(parse("5 kg held, rope 60° right, rope 20° right"))


def test_a_movable_pulley_shares_the_rope() -> None:
    rng = random.Random(6)
    for _ in range(100):
        place = rng.choice(["on floor, μ = 0.2", "hanging", "on slope 30°, μ = 0.1"])
        case = parse(
            f"{rng.randint(1, 20)} kg on movable pulley — rope over pulley — "
            f"{rng.randint(1, 20)} kg {place}"
        )
        assert isinstance(case, Movable)
        other, load = solve(case).bodies
        size = (other.acceleration[0] ** 2 + other.acceleration[1] ** 2) ** 0.5
        assert size == pytest.approx(2 * abs(load.acceleration[1]), abs=1e-9)


def test_lifts_and_lorries() -> None:
    assert isinstance(parse("70 kg in lift, a = 1.5 m/s² down"), Lift)
    assert value("70 kg in lift, a = 1.5 m/s² down", "N") == pytest.approx(581)
    assert value("? kg in lift, a = 2 m/s² up, N = 590 N", "m") == pytest.approx(50)
    assert value("60 kg in lift, N = 500 N", "a") == pytest.approx(1.46667, rel=1e-4)
    assert isinstance(parse("box on lorry, μ = 0.35"), Carried)
    assert "slides" in solve(parse("5 kg on lorry, μ = 0.2, a = 3 m/s²")).headline


def test_a_wall_needs_a_push() -> None:
    assert parse("5 kg on wall, F = 80 N into").blocks[0].place is Place.WALL
    assert value("5 kg on wall, μs = 0.5, μk = 0.4, F = 80 N into", "a") == pytest.approx(3.4)


# ----- How things are written ----------------------------------------------------------------


def test_final_answers_have_three_figures() -> None:
    assert [final(x, "N") for x in (29.4, 4.9, 8.487, 0.05, 1234.5)] == [
        "29.4 N",
        "4.90 N",
        "8.49 N",
        "0.0500 N",
        "1230 N",
    ]
    STYLE.figures = 2
    assert final(8.487, "N") == "8.5 N"
    assert number(8.4871) == "8.49"


def test_symbols_follow_the_course() -> None:
    STYLE.normal, STYLE.weight = "R", "mg"
    text = said(solve(parse("5 kg on slope 30°, μ = 0.2")))
    assert "R = m g cos 30°" in text and "W =" not in text


def test_fractions_on_one_line() -> None:
    assert plain(fraction("a + b", "2")) == "(a + b)/2"
    assert plain(fraction("m g", "M + m")) == "m g/(M + m)"
    assert plain(f"x = {fraction('1', 'μ g')}") == "x = 1/(μ g)"


def test_the_solver_is_told_about_joints() -> None:
    pushed = Chain((1.0, 1.0), (4.0, 0.0), (0.0, 0.0), (0.0, 0.0), joints=(TOUCH,))
    assert solve_chain(pushed).tension[1] == pytest.approx(-2.0)
    pulled = replace(pushed, drive=(0.0, 4.0))
    assert solve_chain(pulled).acceleration == pytest.approx((0.0, 4.0))


# ----- Found by the reviews ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "key", "expected"),
    [
        ("5 kg on slope ?°, μ = 0.2, F = 20 N up, constant speed up", "θ", 12.3),
        ("5 kg on floor, F = 20 N right at ?° above, μ = 0.2, constant speed right", "φ", 72.6),
        ("5 kg on slope 30°, friction = ? N, at rest", "f", 24.5),
        ("3 kg on slope 30°, μ = ?, goes down with u = 0 m/s s = 2 m t = 1.5 s", "v", 2.6667),
        ("1200 kg on floor, F = 3000 N right; after v = 20 m/s", "t", 8.0),
        (
            "2 kg on floor, resistance = 0.8 N, F = ? N right by spring 80 N/m, a = 1.2 m/s² right",
            "x",
            0.04,
        ),
        ("wall — spring k = ? N/m — 0.5 kg on floor, period = 0.8 s", "k", 30.843),
        ("wall — spring k = 80 N/m — ? kg on floor, period = 0.63 s", "m", 0.80429),
        ("wall — spring k = 140 N/m, natural length 20 cm — 4 kg on slope 30°", "length", 0.34),
        ("5 kg pushed, F1 = 12 N right, F2 = 9 N up", "a", 3.0),
        ("point pushed, F1 = 8 N right, F2 = 6 N at 120°", "F", 7.2111),
        ("160 kg on lorry, μ = 0.42, brakes from 15 m/s", "s", 27.332),
        ("4 kg on slope 30°, μ = 0.3, resistance = 5 N", "f", 10.184),
        (
            "2 kg on top of 5 kg, μ = 0.4 between, μ = 0.1 with floor, constant speed, F = ? N on top",
            "F",
            6.86,
        ),
    ],
)
def test_added_after_the_reviews(text: str, key: str, expected: float) -> None:
    case = parse(text)
    assert parse(write(case)) == case
    assert value(text, key) == pytest.approx(expected, rel=2e-3)


def test_an_angle_to_the_horizontal_on_a_slope() -> None:
    """20 N at 30° to the horizontal is parallel to a 30° slope: it used to be read as 60°."""
    assert value("5 kg on slope 30°, F = 20 N at 30° to the horizontal", "N") == pytest.approx(
        42.435245
    )
    assert value("5 kg on slope 20°, F = 30 N at 30° above the horizontal", "a") == pytest.approx(
        2.557, rel=1e-3
    )


def test_an_unknown_coefficient_beside_a_known_one() -> None:
    """Both used to be called μ in the equation, which mixed them up."""
    text = "2 kg on floor, μ = 0.3 — rope — 3 kg on floor, μ = ?, F = 30 N right, a = 1 m/s² right"
    solution = solve(parse(text))
    assert solution.answers[0].symbol == "μ_B"
    assert solution.answers[0].value == pytest.approx((30 - 5 - 0.3 * 19.6) / 29.4)


def test_every_form_taught_to_an_assistant_is_read() -> None:
    """The instructions for an AI chat are only useful if the app reads what they teach."""
    from mechanicscanvas.api import for_an_assistant

    text = for_an_assistant("A question?")
    assert text.endswith("Question: A question?")
    forms = [line[2:] for line in text.splitlines() if line.startswith("- ")]
    alone = [
        line for line in forms if re.match(r"\d+ kg (in|on top|held|on movable|on lorry)", line)
    ]
    assert len(alone) == 5
    for line in alone:
        solve(parse(line.split(" (")[0]))
    after_a_block = next(line for line in forms if line.startswith("after a block")).split(": ", 1)[
        1
    ]
    for words in after_a_block.replace(" (into a slope)", "").split(" | "):
        place = "on slope 20°" if "horizontal" in words or "up" in words else "on floor"
        parse(f"5 kg {place}, {words}")
    known = next(line for line in forms if line.startswith("what is known")).split(": ", 1)[1]
    for words in known.split(" | "):
        place = "on slope 20°" if "up" in words or "down" in words else "on floor"
        parse(f"5 kg {place}, μ = 0.2, F = ? N, {words}")


# ----- Letters on a spring, answers in terms of g, and rounding ----------------------------------


@pytest.mark.parametrize(
    ("text", "answers"),
    [
        (
            "ceiling — spring k = k — m hanging; find x period",
            {"x": "m g/k", "period": "2π √(m/k)"},
        ),
        ("wall — spring k = k — 2m on slope θ; find x", {"x": "2m g sin θ/k"}),
        ("wall — spring k = k — m on floor; find period", {"period": "2π √(m/k)"}),
        (
            "2m hanging — rope over pulley — 5m hanging; find a T",
            {"a": "3g/7 = 4.20 m/s²", "T": "20m g/7"},
        ),
        ("m on floor — rope over pulley — m hanging; find a", {"a": "g/2 = 4.90 m/s²"}),
        ("m on floor, μ = μ, v = v right; find s", {"s": "v²/(2μ g)"}),
        (
            "m on slope θ, μ = μ, v = u up; find s t",
            {"s": "u²/(2g(sin θ + μ cos θ))", "t": "u/(g(sin θ + μ cos θ))"},
        ),
        ("m on slope θ, μ = μ, v = v₀ up; find a", {"a": "g(sin θ + μ cos θ)"}),
        ("5 kg on floor, F = 10 N left, v = v right; find s", {"s": "m v²/(2F)"}),
    ],
)
def test_answers_in_letters(text: str, answers: dict[str, str]) -> None:
    found = {a.key: plain(a.text) for a in solve(parse(text)).answers if a.asked}
    assert found == answers


def test_a_rubbing_block_on_a_spring_needs_numbers() -> None:
    with pytest.raises(ProblemError, match="no friction"):
        solve(parse("wall — spring k = k — m on floor, μ = μ"))


@pytest.mark.parametrize(
    ("value", "shown"),
    [(9.8 * 2 * math.sin(math.radians(30)) / 80, "0.123"), (2.675, "2.68"), (-0.0125, "−0.0125"),
     (99.95, "100"), (1.005, "1.01"), (1234.5, "1230"), (0.24499999, "0.245"), (2.5e-7, "2.5e−07")],
)  # fmt: skip
def test_halves_are_rounded_up(value: float, shown: str) -> None:
    assert number(value, 3) == shown


def test_the_headline_gives_the_stretch_that_was_asked_for() -> None:
    assert solve(parse("ceiling — spring k = 80 N/m — 2 kg hanging; find x")).headline == (
        "The spring is stretched by 0.245 m"
    )


@pytest.mark.parametrize(
    ("text", "headline", "direction"),
    [
        (
            "point held, F1 = 60 N right, F2 = 85 N at 130°, P = ? N at ?",
            "The forces balance: P = 65.3 N, pointing 85.3° below the horizontal, to the left",
            265.3,
        ),
        (
            "point pushed, F1 = 3 N left, F2 = 4 N down",
            "The resultant is 5.00 N, 53.1° below the horizontal, to the left",
            233.13,
        ),
        (
            "2 kg pushed, F1 = 3 N left, F2 = 4 N down; find a",
            "It accelerates at 2.50 m/s², 53.1° below the horizontal, to the left",
            233.13,
        ),
    ],
)
def test_directions_say_which_side(text: str, headline: str, direction: float) -> None:
    solution = solve(parse(text))
    found = next(a.value for a in solution.answers if a.key == "direction")
    assert found == pytest.approx(direction, abs=0.05)
    assert solution.headline == headline


# ----- What an independent reviewer found before 1.0 ------------------------------------------


def _solved(text: str) -> tuple[Solution, dict[str, str]]:
    solution = solve(parse(text))
    return solution, {a.symbol: plain(a.text) for a in solution.answers}


def _working(solution: Solution) -> str:
    return "\n".join(plain(line) for step in solution.steps for line in step.lines)


def _check(text: str, symbol: str, typed: str) -> tuple[bool, str]:
    answers = api.solution(text)["answers"]
    number = next(n for n, a in enumerate(answers) if a["symbol"] == symbol)
    found = api.check_answer(text, number, typed)
    return found["ok"], found["text"]


@pytest.mark.parametrize(
    "text",
    [
        "wall — spring k = ? N/m — 0.5 kg on floor, period = 0.8 s; find k",
        "ceiling — spring k = ? N/m — 2 kg hanging, period = 1.2 s; find k",
        "ceiling — spring k = 200 N/m — ? kg hanging, period = 0.5 s",
    ],
)
def test_a_known_period_is_described_and_solved(text: str) -> None:
    found = api.solution(text)
    assert found["ok"]
    assert "swings to and fro with a period of" in found["words"]
    assert found["answers"][0]["asked"]


@pytest.mark.parametrize(
    "text",
    [
        "5 kg on floor, μ = 0.4, F = ? N right at 75° below, at rest",
        "5 kg on slope 30°, μ = 0.8, F = ? N down at 60° below the slope, at rest",
        "? kg on slope 20°, μ = 0.5, at rest",
    ],
)
def test_some_things_never_slip(text: str) -> None:
    solution, answers = _solved(text)
    assert "any value" in answers.values()
    assert "stays at rest, whatever" in solution.headline


def test_nothing_holds_a_block_on_too_steep_a_slope() -> None:
    with pytest.raises(ProblemError, match="No mass can hold"):
        solve(parse("? kg on slope 40°, μ = 0.5, at rest"))


def test_a_range_of_masses_gives_ranges_for_the_other_forces() -> None:
    text = "6 kg on slope 25°, μ = 0.3 — rope over pulley — ? kg hanging, at rest; find m T"
    solution, answers = _solved(text)
    assert answers["m_B"] == "0.904 kg to 4.17 kg"
    assert answers["T"] == "8.86 N to 40.8 N"
    assert answers["f_A"] == "16.0 N up the slope to 16.0 N down the slope"
    assert "as an example" in _working(solution)
    assert solution.headline.endswith("for m_B from 0.904 kg to 4.17 kg")
    # No number is marked against the example that is drawn.
    assert not solution.rows
    assert all(a["number"] is False for a in api.solution(text)["answers"] if a["symbol"] == "T")


def test_one_limit_gives_one_sided_ranges() -> None:
    assert _solved("5 kg on wall, μ = 0.4, F = ? N right, at rest")[1]["N"] == "at least 123 N"
    answers = _solved("4 kg on floor, μ = 0.3 — rope over pulley — ? kg hanging, at rest")[1]
    assert (answers["T"], answers["N_A"]) == ("up to 11.8 N", "39.2 N")


@pytest.mark.parametrize(
    ("text", "symbol", "typed", "right", "says"),
    [
        ("5 kg on slope 30°, μ = 0.2", "a", "3.2 m/s² down the plane", True, "Right."),
        ("5 kg on slope 30°, μ = 0.2", "a", "3.2 m/s² downhill", True, "Right."),
        ("5 kg on slope 30°, μ = 0.2", "a", "3.2 m/s² uphill", False, "other way"),
        ("5 kg on slope 30°, μ = 0.2", "a", "3.2 N down the plane", False, "unit is not"),
        ("6 kg on floor — rope — 4 kg on floor, F = 30 N right", "a", "3 m/s² A and B to the right", True, "Right."),
        ("5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging", "T", "24.5", False, "friction on A was"),
        ("5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging", "T", "24.4", False, "wrong direction"),
        ("15 kg on slope 46°", "N", "106 N", False, "along the slope"),
        ("15 kg on slope 46°", "N", "103 N", True, "two figures"),
    ],
)  # fmt: skip
def test_marking_is_fair(text: str, symbol: str, typed: str, right: bool, says: str) -> None:
    ok, remark = _check(text, symbol, typed)
    assert ok is right
    assert says in remark


BRAKING = (
    "400 kg on floor, resistance = 100 N, v = 20 m/s right — rod — "
    "1000 kg on floor, resistance = 300 N, braking = 2800 N"
)


def test_resistance_and_brakes_are_two_answers() -> None:
    solution, answers = _solved(BRAKING)
    assert (answers["R_A"], answers["R_B"], answers["B_B"]) == ("100 N", "300 N", "2800 N")
    assert _check(BRAKING, "R_B", "300 N")[0]
    ok, remark = _check(BRAKING, "T", "-814 N")
    assert ok and "pushes" in remark
    assert "braking force B_B" in _working(solution)
    assert "Resistance and the brakes act the other way" in _working(solution)


def test_a_symbol_and_its_number_stand_in_the_same_place() -> None:
    working = _working(solve(parse("10 kg on slope 20°, μ = 0.25, F = ? N up, constant speed up")))
    assert "F = m g(sin 20° + μ cos 20°) = 33.52 + 23.02" in working


def test_after_it_turned_round_both_distances_are_given() -> None:
    text = "4 kg on floor, μ = 0.25, v = 6 m/s right, F = 20 N left; after 3 s"
    solution = solve(parse(text))
    assert {a.name: a.text for a in solution.answers if a.key == "s"} == {
        "distance before it stops": "2.42 m",
        "whole distance travelled": "8.56 m",
        "distance from its starting point": "3.72 m",
    }
    assert "travelled after 3 s and how far it is from the starting point" in describe(
        solution.case
    )
    assert "whole distance travelled: s = 8.56 m" in api.as_text(f"{text}; find s")


def test_the_acceleration_does_not_seem_to_turn_round() -> None:
    working = _working(solve(parse("2 kg hanging, v = 5 m/s up")))
    assert working.count("a = 9.8 m/s² downwards") == 2


def test_the_landing_is_told_before_what_it_causes() -> None:
    text = "2 kg hanging — rope over pulley — 3 kg hanging, 1.2 m above ground; find v height"
    working = _working(solve(parse(text)))
    told = (
        "B reaches the ground",
        "A slows down",
        "Altogether A rises",
        "A moves downwards, speeding",
    )
    places = [working.index(words) for words in told]
    assert places == sorted(places)


@pytest.mark.parametrize(
    ("text", "there", "missing"),
    [
        ("80 kg hanging, resistance = ? N, constant speed down", "The resistance points against", "Sliding friction"),
        ("5 kg on slope 30°, F = ? N up, constant speed up", "constant speed", "riction"),
        ("5 kg on floor, F = 20 N right, resistance = 50 N", "resistance can supply that", "riction"),
        ("60 kg in lift, N = 500 N", "N = 500 N. That is less than the weight", "m/s²\nThat is"),
        ("6 kg on movable pulley — rope over pulley — 3 kg hanging", "just what A needs", "of friction"),
        ("6 kg on movable pulley — rope over pulley — 4 kg on slope 30°, μ = 0.2",
         "a = (M g − 2 m g sin θ − 2 f)/(M + 4 m) = (58.8 − 39.2 − 13.58)/(6 + 4 × 4)", "2 × 3.01"),
        ("3 kg on slope 30°, μ = 0.1 — touching — 2 kg on slope 30°, μ = 0.5", "As long as blocks touch", "joined"),
    ],
)  # fmt: skip
def test_sentences_fit_the_problem(text: str, there: str, missing: str) -> None:
    working = _working(solve(parse(text)))
    assert there in working
    assert missing not in working


def test_blocks_over_a_pulley_do_not_both_go_up() -> None:
    words = describe(parse("2 kg hanging — rope over pulley — 3 kg hanging, v = 1 m/s up"))
    assert "B is moving upwards" in words


def test_friction_that_may_point_either_way_lies_along_the_slope() -> None:
    body = api.solution("wall — spring k = 100 N/m — 2 kg on slope 30°, μ = 0.3")["bodies"][0]
    angle = next(a["angle"] for a in body["arrows"] if a["kind"] == "friction")
    assert angle % 180 == pytest.approx(30) or angle % 180 == pytest.approx(150)


@pytest.mark.parametrize(
    ("text", "slot"),
    [
        ("5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging", Slot("mass", 1)),
        ("5 kg on slope 30°, μ = 0.2", Slot("friction", 0)),
        ("5 kg on slope 30°, μ = 0.2, F = 10 N up", Slot("force", 0)),
    ],
)
@pytest.mark.parametrize("target", [2.0, -2.0])
def test_a_value_that_is_found_gives_the_acceleration(text: str, slot: Slot, target: float) -> None:
    problem = parse(text)
    assert isinstance(problem, Problem)
    found = find_value(problem, slot, Wanted("acceleration"), target)
    assert found.values
    for one in found.values:
        made = analyse(with_value(problem, slot, one.value)).outcome.acceleration[0]
        assert abs(made) == pytest.approx(2.0)


def test_far_too_many_blocks_are_refused() -> None:
    with pytest.raises(ProblemError, match="40 blocks; 6 is the most"):
        parse(" — rope — ".join(["1 kg on floor"] * 40))


def test_the_chosen_g_is_used_unless_the_text_gives_its_own() -> None:
    assert api.read("5 kg on slope 30°", 10)["text"] == "5 kg on slope 30°; g = 10"
    assert "g =" not in api.read("5 kg on slope 30°; g = 9.8", 10)["text"]


@pytest.mark.parametrize("seed", range(40))
def test_ranges_hold_for_every_value_inside_them(seed: int) -> None:
    """Between the limits everything rests, and the other forces stay in the ranges given."""
    draw = random.Random(seed)
    mass, angle = draw.randint(2, 9), draw.randint(10, 60)
    mu = draw.choice([0.1, 0.2, 0.3, 0.4, 0.6])
    text = draw.choice(
        [
            f"{mass} kg on slope {angle}°, μ = {mu} — rope over pulley — ? kg hanging, at rest",
            f"{mass} kg on slope {angle}°, μ = {mu}, P = ? N up, at rest",
            f"{mass} kg on slope {angle}°, μ = {mu}, P = ? N up at {draw.randint(5, 30)}° above, at rest",
            f"{mass} kg on slope {angle}°, μ = {mu}, P = ? N horizontal, at rest",
        ]
    )
    problem = parse(text)
    assert isinstance(problem, Problem) and problem.unknown is not None
    settled = settle(problem)
    if settled.limits is None or settled.limits == (None, None):
        return
    low, high = settled.limits
    solution = solve(problem)
    begin, end = low if low is not None else 0.0, high if high is not None else 3 * (low or 1.0)
    bare = replace(problem, unknown=None, given=None)
    for part in (0.001, 0.2, 0.5, 0.8, 0.999):
        made = analyse(with_value(bare, problem.unknown, begin + part * (end - begin)))
        assert made.at_rest
        for index, normal in enumerate(made.normal):
            _within(solution, symbol(problem, "N", index), normal)
            _within(solution, symbol(problem, "f", index), abs(made.outcome.friction[index]))
        if len(problem.blocks) == 2:
            _within(solution, "T", made.outcome.tension[1])
    for limit, beyond in ((low, 0.99), (high, 1.01)):
        if limit is not None:
            assert not analyse(with_value(bare, problem.unknown, limit * beyond)).at_rest


def _within(solution: Solution, name: str, size: float) -> None:
    answer = next((a for a in solution.answers if a.symbol == name), None)
    if answer is None:
        return
    ends = [float(x) for x in re.findall(r"\d+(?:\.\d+)?(?= N)", answer.text)]
    slack = 0.006 * max(ends) + 0.01
    if answer.text.startswith("at least"):
        assert size >= ends[0] - slack
    elif answer.text.startswith(("at most", "up to")) or "slope" in answer.text:
        assert size <= max(ends) + slack
    else:
        assert min(ends) - slack <= size <= max(ends) + slack


def test_a_picture_of_one_value_among_many_says_so() -> None:
    text = "6 kg on slope 25°, μ = 0.3 — rope over pulley — ? kg hanging, at rest"
    assert "for example" in api.frame(text, 0, True, (), False)
    # While someone tries it, the picture gives nothing away.
    assert "for example" not in api.frame(text, 0, True, (), True)
    assert "for example" not in api.frame("5 kg on slope 30°, μ = 0.2", 0, True, (), False)


# ----- Filling in a set-up ------------------------------------------------------------------------


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda example: example.title)
def test_every_set_up_can_be_filled_in(example) -> None:
    """Each number has a box, and another number in any box gives a problem that is solved."""
    assert write(parse(example.text)) == example.text
    fields = api.solution(example.text)["fields"]
    assert fields
    names = [(f["block"], f["label"]) for f in fields]
    assert len(set(names)) == len(names)
    for field in fields:
        if not re.fullmatch(r"\d+(?:\.\d+)?", field["value"]):
            continue
        typed = f"{float(field['value']) * 1.1 or 0.1:.4g}"
        if field["label"] == "end speed" and field["value"] == "0":
            continue
        changed = api.change(example.text, field["slot"], typed)
        assert changed["ok"], (field, changed)
        assert changed["text"] != example.text
        after = api.solution(changed["text"])
        assert after["ok"], (field, after)
        again = next(f for f in after["fields"] if f["slot"] == field["slot"])
        assert float(again["value"]) == pytest.approx(float(typed))


@pytest.mark.parametrize("text", NOTATIONS.values())
def test_the_boxes_name_every_number(text: str) -> None:
    written = write(parse(text))
    for box in boxes(written):
        assert written[box.start : box.end] == box.value
        assert box.label != "value" or re.search(r"\d[mM]", written)


def test_a_box_takes_units_and_refuses_nonsense() -> None:
    stack = "3 kg on top of 5 kg, μ = 0.4 between, F = 30 N on top"
    assert api.change(stack, ["box", 0, 0], "500 g")["text"].startswith("0.5 kg on top")
    assert api.change(stack, ["box", 3, 0], "0.04 kN")["text"].endswith("F = 40 N on top")
    assert "negative" in api.change(stack, ["box", 3, 0], "-3")["error"]
    assert "not a number" in api.change(stack, ["box", 3, 0], "lots")["error"]
    spring = "ceiling — spring k = 200 N/m, stretched 8 cm — 3 kg hanging"
    stretch = next(f for f in api.fields(spring)["fields"] if f["label"] == "stretch")
    assert (stretch["value"], stretch["unit"]) == ("8", "cm")
    assert "stretched 9 cm" in api.change(spring, stretch["slot"], "9")["text"]
    assert "stretched 20 cm" in api.change(spring, stretch["slot"], "0.2 m")["text"]
    below = "10 kg on floor, F = 60 N right at 30° below"
    tilt = next(f for f in api.fields(below)["fields"] if "angle" in f["label"])
    assert (tilt["label"], tilt["value"]) == ("angle of the force, below", "30")
    assert api.change(below, tilt["slot"], "40")["text"].endswith("at 40° below")


@pytest.mark.parametrize(
    "text",
    [
        "A 5 kg block rests on a slope at 30°. Find the friction.",
        "What is the tension in the rope?",
        "A 70 kg man stands in a lift accelerating upwards at 2 m/s². Find the normal force.",
        "A 5 kg block slides down a slope at 30 degrees. Find a.",
        "A 10 kg box on a rough floor, μ = 0.3. Find the friction.",
        "Two boxes of 3 kg and 5 kg hang over a pulley. Calculate the acceleration.",
    ],
)
def test_questions_in_words_are_sent_to_the_set_ups(text: str) -> None:
    with pytest.raises(WordsError, match="Start from the example"):
        parse(text)
    assert api.read(text)["words"] is True


def test_a_slip_in_the_short_form_is_named() -> None:
    found = api.read("5 kg on slop 30")
    assert not found["ok"] and not found["words"] and "slop" in found["error"]
