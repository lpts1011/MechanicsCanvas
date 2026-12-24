"""Marking diagrams and answers, new problems to practise, and problems put into words."""

from __future__ import annotations

import json
import math
import random
import re
from dataclasses import replace

import pytest
from corpus import DATA
from problems import random_problem

from mechanicscanvas.domain.problem import Problem, ProblemError
from mechanicscanvas.examples import EXAMPLES
from mechanicscanvas.study.describe import describe
from mechanicscanvas.study.marking import AnswerMark, Marked, mark_answer, mark_diagram
from mechanicscanvas.study.notation import Case, parse, write
from mechanicscanvas.study.practice import another
from mechanicscanvas.study.solution import Body, Solution
from mechanicscanvas.study.worked import solve

TEXTS = list(
    dict.fromkeys(
        [example.text for example in EXAMPLES]
        + list(json.loads((DATA / "notations.json").read_text("utf-8")).values())
    )
)
#: Situations the lists above leave out.
MORE = [
    "80 kg in lift, N = 900 N",
    "? kg in lift, a = 2 m/s² down, N = 500 N",
    "80 kg in lift, lift 500 kg, a = 1 m/s² down",
    "5 kg on lorry, μs = 0.4, μk = 0.3, a = 3 m/s²",
    "5 kg on lorry, μs = 0.4, μk = 0.3, a = 6 m/s²",
    "box on lorry, a = 3 m/s²",
    "5 kg on front of cart, μ = 0.5, a = 25 m/s²",
    "2 kg on top of 5 kg, μ = 0.4 between, μ = 0.1 with floor, F = 30 N on bottom",
    "2 kg on top of 5 kg, μ = 0.4 between, tied to wall, F = 30 N on bottom",
    "? kg held, rope 30° left = 40 N, rope 50° right",
    "6 kg held, rope level left, rope 40° right",
    "12 kg on movable pulley, F = 80 N",
    "6 kg on movable pulley — rope over pulley — B = 4 kg on slope 20°, μ = 0.2",
    "3 kg hanging",
    "85 kg hanging, resistance = 500 N",
    "4 kg on slope 30°, μ = 0.1, resistance = 5 N",
    "8 kg on floor, μ = 0.3, resistance = 5 N, F = 20 N right",
    "2 kg hanging — rope over pulley — 3 kg hanging — rope — 1 kg hanging; g = 10",
    "2 kg on floor — rope — 3 kg on floor, μ = 0.1 — rope over pulley — 1 kg hanging",
    "wall — rope — 4 kg on slope 40°, μ = 0.2",
    "ceiling — rope — 2 kg hanging — rope — 3 kg hanging",
]
ALL = TEXTS + MORE
SLOPE = "5 kg on slope 30°, μ = 0.2"
STILL = "5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging"


def random_solutions(count: int, seed: int) -> list[Solution]:
    rng = random.Random(seed)
    found = []
    while len(found) < count:
        try:
            found.append(solve(random_problem(rng)))
        except ProblemError:
            continue
    return found


# ----- Free-body diagrams -------------------------------------------------------------------


def true_arrows(body: Body) -> list[tuple[str, float]]:
    return [
        (arrow.kind, math.degrees(math.atan2(arrow.y, arrow.x)))
        for arrow in body.arrows
        if arrow.size > 1e-3
    ]


def check_marking(solution: Solution, rng: random.Random) -> None:
    for body in solution.bodies:
        drawn = [(kind, angle + rng.uniform(-9, 9)) for kind, angle in true_arrows(body)]
        rng.shuffle(drawn)
        whole = mark_diagram(solution, body, drawn)
        assert whole.complete, (write(solution.case), body.name, whole)
        assert sorted(mark.index for mark in whole.marks) == list(range(len(drawn)))
        for n in range(len(drawn)):
            marked = mark_diagram(solution, body, drawn[:n] + drawn[n + 1 :])
            assert not marked.complete, (write(solution.case), body.name, drawn[n])
            missing = [mark for mark in marked.marks if mark.index is None]
            assert missing and all(mark.kind and mark.text.endswith("?") for mark in missing)
        extra = mark_diagram(solution, body, [*drawn, ("motion", 0.0)])
        assert not extra.complete
        assert "motion needs no force" in extra.marks[-1].text


@pytest.mark.parametrize("text", ALL)
def test_the_true_diagram_is_complete_and_no_arrow_can_be_left_out(text: str) -> None:
    check_marking(solve(parse(text)), random.Random(text))


def test_diagrams_of_random_problems() -> None:
    rng = random.Random(4)
    for solution in random_solutions(300, 11):
        check_marking(solution, rng)


def test_any_drawing_gets_one_mark_per_arrow() -> None:
    kinds = ["weight", "normal", "friction", "tension", "push", "spring", "applied", "drag"]
    rng = random.Random(8)
    for solution in random_solutions(150, 12):
        for body in solution.bodies:
            drawn = [
                (rng.choice([*kinds, "motion"]), rng.uniform(-400, 400))
                for _ in range(rng.randint(0, 6))
            ]
            marked = mark_diagram(solution, body, drawn)
            assert [m.index for m in marked.marks if m.index is not None] == list(range(len(drawn)))
            assert all(mark.text for mark in marked.marks)
            assert marked.complete == all(mark.ok for mark in marked.marks)


def marked(text: str, body: int, *drawn: tuple[str, float]) -> Marked:
    solution = solve(parse(text))
    return mark_diagram(solution, solution.bodies[body], drawn)


RIGHT_ON_SLOPE = (("weight", 270.0), ("normal", 120.0), ("friction", 30.0))


def test_wrong_directions_are_explained() -> None:
    weight, normal, friction = RIGHT_ON_SLOPE
    turned = marked(SLOPE, 0, ("weight", 300.0), normal, friction)
    assert "straight down" in turned.marks[0].text
    turned = marked(SLOPE, 0, weight, ("normal", 90.0), friction)
    assert "right angles to the slope" in turned.marks[1].text
    turned = marked(SLOPE, 0, weight, normal, ("friction", 210.0))
    assert "slide down the slope, so friction points up the slope" in turned.marks[2].text
    assert not turned.complete
    # Nothing is reported as missing: the force is there, only turned.
    assert all(mark.index is not None for mark in turned.marks)


def test_friction_at_rest_points_against_the_tendency_to_slide() -> None:
    """The hanging block pulls this one up the slope, so friction points down it."""
    turned = marked(STILL, 0, ("weight", 270), ("normal", 120), ("tension", 30), ("friction", 30))
    assert not turned.complete
    assert "Without friction A would slide up the slope, so friction points down the slope" in (
        turned.marks[3].text
    )


@pytest.mark.parametrize(
    ("text", "body", "arrow", "said"),
    [
        ("3 kg on slope 25°", 0, ("friction", 25), "smooth"),
        (STILL, 1, ("normal", 90), "hangs in the air"),
        (STILL, 1, ("friction", 90), "touches no surface"),
        (SLOPE, 0, ("normal", 90), "One surface gives one normal force"),
        (SLOPE, 0, ("tension", 30), "No rope is tied"),
        (SLOPE, 0, ("motion", 210), "motion needs no force"),
        (SLOPE, 0, ("spring", 210), "no spring"),
        (SLOPE, 0, ("weight", 270), "One weight is enough"),
        ("4 kg on floor, μ = 0.3", 0, ("friction", 180), "nothing tries to make"),
    ],
)
def test_forces_that_do_not_belong(text: str, body: int, arrow: tuple, said: str) -> None:
    solution = solve(parse(text))
    drawn = [*true_arrows(solution.bodies[body]), arrow]
    found = mark_diagram(solution, solution.bodies[body], drawn)
    assert not found.complete
    assert [mark.ok for mark in found.marks] == [True] * (len(drawn) - 1) + [False]
    assert said in found.marks[-1].text


def test_a_movable_pulley_needs_two_tensions() -> None:
    text = "12 kg on movable pulley, F = ? N, constant speed"
    one = marked(text, 0, ("weight", 270), ("tension", 90))
    assert not one.complete
    assert "Count the ropes" in one.marks[-1].text
    assert marked(text, 0, ("weight", 270), ("tension", 90), ("tension", 88)).complete


def test_friction_that_can_point_either_way() -> None:
    held = "6 kg on slope 25°, μ = 0.3 — rope over pulley — ? kg hanging, at rest"
    for way in (25, 205):
        both = marked(held, 0, ("weight", 270), ("normal", 115), ("tension", 25), ("friction", way))
        assert both.complete
        assert "either way" in both.marks[3].text
    across = marked(held, 0, ("weight", 270), ("normal", 115), ("tension", 25), ("friction", 90))
    assert not across.complete


def test_fair_names_for_the_same_force_are_accepted() -> None:
    touching = "3 kg on floor, F = 24 N right — touching — 5 kg on floor"
    assert marked(touching, 1, ("weight", 270), ("normal", 90), ("normal", 0)).complete
    pulled = "6 kg on floor — rope — 4 kg on floor, F = 30 N right"
    arrows = (("weight", 270), ("normal", 90), ("tension", 180), ("tension", 0))
    assert marked(pulled, 1, *arrows).complete
    # The wrong name in the right place is a mistake, but nothing is missing as well.
    named = marked(SLOPE, 0, ("weight", 270), ("normal", 120), ("applied", 30))
    assert [mark.ok for mark in named.marks] == [True, True, False]
    assert "another name" in named.marks[2].text


def test_hints_do_not_name_the_missing_force() -> None:
    empty = marked(SLOPE, 0)
    assert [mark.kind for mark in empty.marks] == ["weight", "normal", "friction"]
    for mark in empty.marks:
        assert mark.kind not in mark.text
        assert mark.text.endswith("?")


# ----- Answers ------------------------------------------------------------------------------


def check_true_answers(solution: Solution) -> None:
    for answer in solution.answers:
        if answer.value is None:
            continue
        typed = [f"{answer.value:.3g} {answer.unit}", f"{answer.value:.2g}", answer.text]
        for text in typed:
            found = mark_answer(solution.case, solution, answer, text)
            assert found.ok, (write(solution.case), answer.name, text, found.text)


@pytest.mark.parametrize("text", ALL)
def test_the_true_answer_is_right(text: str) -> None:
    check_true_answers(solve(parse(text)))


def test_true_answers_of_random_problems() -> None:
    for solution in random_solutions(200, 13):
        check_true_answers(solution)


def typed(text: str, key: str, answer: str) -> AnswerMark:
    solution = solve(parse(text))
    wanted = next(a for a in solution.answers if a.key == key)
    return mark_answer(solution.case, solution, wanted, answer)


@pytest.mark.parametrize(
    "answer",
    ["3.20 m/s²", "3.2 m/s^2", "3.2 ms-2", "3.2 m s⁻²", "320 cm/s²", "a = 3,2 m/s/s", "0.32e1 m/s2"]
    + ["3.2 m/s² down the slope", "≈ 3.2 m/s²", "0.0032 × 10³ m/s²"],
)
def test_ways_of_writing_a_right_answer(answer: str) -> None:
    assert typed(SLOPE, "a", answer) == AnswerMark(True, "Right.")


def test_units_signs_and_rounding() -> None:
    bare = typed(SLOPE, "a", "3.2")
    assert bare.ok and "m/s²" in bare.text
    assert not typed(SLOPE, "a", "3.2 N").ok
    minus = typed(SLOPE, "a", "-3.2 m/s²")
    assert minus.ok and "direction" in minus.text
    assert not typed(SLOPE, "N", "-42.4 N").ok
    assert not typed(SLOPE, "a", "3.2 m/s² up").ok
    rough = typed(SLOPE, "a", "3")
    assert not rough.ok and "rounded" in rough.text
    loose = typed(SLOPE, "a", "3.17 m/s²")
    assert loose.ok and "last ones are off" in loose.text
    for nonsense in ("", "abc", "3.2.1", "1/0", "1e999"):
        assert not typed(SLOPE, "a", nonsense).ok


def test_another_g_is_accepted_with_a_remark() -> None:
    sin, cos = math.sin(math.radians(30)), math.cos(math.radians(30))
    ten = typed(SLOPE, "a", f"{10 * (sin - 0.2 * cos):.3g} m/s²")
    assert ten.ok and "g = 10" in ten.text and "9.8" in ten.text


_SIN, _COS = math.sin(math.radians(30)), math.cos(math.radians(30))
_PULL = "12 kg on floor, μ = 0.15, F = 60 N right at 35° above"
_ATWOOD = "3 kg hanging — rope over pulley — 5 kg hanging"
_BRAKES = "1200 kg on floor, braking = ? N, goes right with u = 24 m/s v = 0 m/s s = 60 m"
_CRATE = "20 kg on floor, μs = 0.45, μk = 0.3, F = 100 N right"
_LIFT = "70 kg in lift, a = 1.5 m/s² up"
_PLANK = "3 kg on top of 5 kg, μs = 0.5 between, μk = 0.4 between, F = 30 N on top"


@pytest.mark.parametrize(
    ("text", "key", "wrong", "said"),
    [
        (STILL, "f", 0.2 * 5 * 9.8 * _COS, "largest value"),
        (STILL, "a", (4.9 - 0.2 * 49 * _COS) / 8, "largest value"),
        (SLOPE, "a", 4.9, "left out"),
        (SLOPE, "a", 9.8 * (_SIN + 0.2 * _COS), "wrong direction"),
        (SLOPE, "a", 9.8 * (_COS - 0.2 * _SIN), "sine and cosine"),
        (SLOPE, "a", 9.8 * (_SIN - 0.2), "N = m g"),
        (SLOPE, "a", _SIN - 0.2 * _COS, "g was left out"),
        (SLOPE, "N", 49.0, "N = m g"),
        (SLOPE, "N", 24.5, "part of the weight along the slope"),
        (_PULL, "N", 12 * 9.8, "N = m g"),
        (_PULL, "N", 12 * 9.8 + 60 * math.sin(math.radians(35)), "wrong way"),
        (_ATWOOD, "T", 49.0, "weight of B"),
        (_ATWOOD, "a", 2 * 9.8 / 5, "only the mass of B"),
        (_CRATE, "a", (100 - 0.45 * 196) / 20, "μs was used"),
        (_BRAKES, "R", 1200 * 24 / 120, "v²"),
        (_LIFT, "N", 686.0, "did not accelerate"),
        (_LIFT, "N", 70 * 8.3, "wrong sign"),
        (_LIFT, "N", 105.0, "total force"),
        (_PLANK, "a", 30 / 8, "move together"),
        ("15 kg held, rope 37° left, rope 53° right", "T", 73.5, "equal share"),
        ("12 kg on movable pulley, F = ? N, constant speed", "F", 117.6, "Two parts"),
        ("3 kg on slope 25°; after 2 m; find a v", "v", 16.57, "square root"),
        ("m on slope ?°, μ = 0.55, about to slip down", "θ", 0.5028, "radians"),
        ("3 kg on floor, F = 24 N right — touching — 5 kg on floor", "C", 24.0, "whole force"),
        ("1.5 kg on wall, μ = 0.4, F = ? N into", "F", 0.4 * 1.5 * 9.8, "multiplied by μ"),
    ],
)
def test_usual_mistakes_are_recognised(text: str, key: str, wrong: float, said: str) -> None:
    found = typed(text, key, f"{wrong:.5g}")
    assert not found.ok
    assert said in found.text, found.text


def test_an_unknown_mistake_points_to_a_step_and_not_to_the_answer() -> None:
    large, small = typed(SLOPE, "a", "7.7 m/s²"), typed(SLOPE, "a", "2.2 m/s²")
    assert "too large" in large.text and "Check step" in large.text
    assert "too small" in small.text
    moving = typed(STILL, "a", "3.3 m/s²")
    assert "whether anything moves" in moving.text


def test_a_diagnosis_never_gives_the_answer_away() -> None:
    rng = random.Random(3)
    for text in ALL:
        solution = solve(parse(text))
        for answer in solution.answers:
            if not answer.value:
                continue
            wrong = answer.value * rng.choice([0.3, 0.5, 0.8, 1.25, 1.7, 2, 9.8, 100])
            found = mark_answer(solution.case, solution, answer, f"{wrong:.4g}")
            assert found.text
            if not found.ok:
                assert not re.search(rf"(?<![\d.]){re.escape(answer.text)}", found.text)


def test_a_formula_cannot_be_marked_as_a_number() -> None:
    assert "formula" in typed("m₁ hanging — rope over pulley — m₂ hanging", "a", "3").text


# ----- Practice -----------------------------------------------------------------------------

#: Only letters, so there is no number to change.
LETTERS = {
    "m₁ hanging — rope over pulley — m₂ hanging",
    "m on floor, μ = μ, F = F right at θ above; find a",
    "m on slope θ, μ = μ; find a",
}


def shape(case: Case) -> str:
    """The problem with its numbers taken out."""
    return re.sub(r"\d+(?:\.\d+)?", "#", write(case))


@pytest.mark.parametrize("text", ALL)
def test_another_problem_like_this_one(text: str) -> None:
    case = parse(text)
    drawn = [another(case, seed) for seed in range(8)]
    assert drawn == [another(case, seed) for seed in range(8)]
    if text in LETTERS:
        assert drawn == [case] * 8
        return
    assert len({write(new) for new in drawn}) > 2
    asked = [a.value for a in solve(case).asked]
    for new in drawn:
        assert new != case
        assert parse(write(new)) == new
        assert type(new) is type(case)
        assert (new.find, new.g) == (case.find, case.g)
        solution = solve(new)
        assert solution.asked
        # An object in free fall is the one case whose answer cannot change.
        if text != "3 kg hanging" and asked[0]:
            assert solution.asked[0].value != pytest.approx(asked[0], rel=0.005)
        for answer in solution.answers:
            if answer.key == "a" and answer.value and case.g == 9.8:
                assert 0.1 <= abs(answer.value) <= 40
            if answer.unit == "N" and answer.value:
                assert answer.value >= 0.5


def test_the_layout_stays() -> None:
    for text in TEXTS:
        case = parse(text)
        if not isinstance(case, Problem) or text in LETTERS:
            continue
        for seed in range(4):
            new = another(case, seed)
            assert isinstance(new, Problem)
            assert (new.joints, new.unknown) == (case.joints, case.unknown)
            assert [b.place for b in new.blocks] == [b.place for b in case.blocks]
            for old, block in zip(case.blocks, new.blocks, strict=True):
                assert [f.direction for f in block.forces] == [f.direction for f in old.forces]
                assert bool(block.static) == bool(old.static)


@pytest.mark.parametrize(
    "text", [SLOPE, STILL, "8 kg on floor, μ = 0.3, F = 40 N right", _CRATE, _PLANK]
)
def test_sometimes_it_moves_and_sometimes_it_does_not(text: str) -> None:
    """Otherwise nobody would learn to check."""
    case = parse(text)
    moved = 0
    for seed in range(40):
        solution = solve(another(case, seed))
        speeds = {body.acceleration for body in solution.bodies}
        moved += len(speeds) > 1 if text == _PLANK else speeds != {(0.0, 0.0)}
        if solution.friction is not None:
            assert abs(solution.friction.needed / solution.friction.available - 1) >= 0.08
    assert 8 <= moved <= 32


def test_random_problems_can_be_practised() -> None:
    for solution in random_solutions(60, 21):
        new = another(solution.case, 1)
        assert parse(write(new)) == new
        solve(new)


# ----- In words -----------------------------------------------------------------------------


def sentences(text: str) -> int:
    return len(re.findall(r"[.?](?= [A-Z]|$)", text))


def numbers(text: str) -> list[float]:
    return [float(x) for x in re.findall(r"(?<![\w.])\d+(?:\.\d+)?", text)]


def check_words(case: Case) -> None:
    words = describe(case)
    assert 2 <= sentences(words) <= 4, words
    assert re.search(r"\b(?:[Ff]ind|[Dd]ecide)\b[^.?]*(?:\.[^ ][^.?]*)*\.$", words), words
    assert not re.search(r"  |\bNone\b|\?|[;,.][;,.]|; [A-Z][a-z]", words), words
    assert not re.search(r"\ba (?:8|11|18|unknown)\b", words), words
    # Every number of the problem is in the question, and "?" is never given away.
    if isinstance(case, Problem):
        for index, block in enumerate(case.blocks):
            hidden = case.unknown is not None and case.unknown.block == index
            if len(case.blocks) > 1:
                assert re.search(rf"\b{block.name}\b", words)
            if not (hidden and case.unknown.kind == "mass") and not hasattr(block.mass, "name"):
                assert float(block.mass) in numbers(words), words
            for number, force in enumerate(block.forces):
                known = not (
                    hidden and case.unknown == replace(case.unknown, kind="force", number=number)
                )
                if known and not hasattr(force.size, "name"):
                    assert float(force.size) in numbers(words), words


@pytest.mark.parametrize("text", ALL)
def test_problems_in_words(text: str) -> None:
    check_words(parse(text))


def test_random_problems_in_words() -> None:
    for solution in random_solutions(200, 31):
        check_words(solution.case)


@pytest.mark.parametrize(
    ("text", "words"),
    [
        (
            "3 kg on slope 25°; after 2 m; find a v",
            "A 3 kg block is released from rest on a smooth slope inclined at 25° to the horizontal. "
            "Find the acceleration of the block and its speed when it has moved 2 m.",
        ),
        (
            SLOPE + "; g = 10",
            "A 5 kg block is released from rest on a rough slope inclined at 30° to the horizontal. "
            "The coefficient of friction between the block and the slope is 0.2. Taking g = 10 m/s², "
            "decide whether the block moves, and find its acceleration if it does or the friction "
            "force on it if it does not.",
        ),
        (
            "2 kg on slope tan 3/4, μ = 1/3, constant speed down; find N",
            "A 2 kg block is on a rough slope inclined at an angle θ to the horizontal, where "
            "tan θ = 3/4. The coefficient of friction between the block and the slope is 1/3. The "
            "block moves down the slope at a constant speed. Find the normal force on the block.",
        ),
        (
            "15 kg held, rope 37° left, rope 53° right",
            "A 15 kg load is held at rest by two ropes: a rope pulling at 37° above the horizontal to "
            "the left, and a rope pulling at 53° above the horizontal to the right. Find the tension "
            "in each rope.",
        ),
    ],
)
def test_exact_words(text: str, words: str) -> None:
    assert describe(parse(text)) == words


def test_a_description_does_not_say_whether_it_moves() -> None:
    """The same words for a slope where it slides and one where it stays."""
    slides, stays = describe(parse(SLOPE)), describe(parse("5 kg on slope 10°, μ = 0.2"))
    assert slides.replace("30°", "10°") == stays
