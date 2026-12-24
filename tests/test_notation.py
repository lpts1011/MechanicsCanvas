from __future__ import annotations

import random
from dataclasses import replace

import pytest
from problems import random_problem

from mechanicscanvas.domain.problem import After, Place, ProblemError
from mechanicscanvas.study.notation import (
    EXAMPLE,
    parse_problem,
    parse_with_notes,
    write,
    write_problem,
)


def test_reads_the_example() -> None:
    problem = parse_problem(EXAMPLE)
    one, two = problem.blocks
    assert (one.name, one.mass, one.place, one.angle) == ("A", 5.0, Place.SLOPE, 30.0)
    assert (one.static, one.kinetic) == (0.2, 0.2)
    assert (two.name, two.place) == ("B", Place.HANGING)
    assert problem.pulleys == (True,)


@pytest.mark.parametrize(
    "text",
    [
        "5kg on a rough 30 degree incline, mu=0.2 -- pulley -- 3kg hanging",
        "5000 g on an inclined plane of 30°，μ=0.2 – string over a pulley – 3 kg hangs",
        "5 kg block on ramp at 30 deg, mu_s = 0.2, mu_k = 0.2 - rope over pulley - 3 kg hanging",
        EXAMPLE.upper().replace("KG", "kg").replace("Μ", "μ"),
    ],
)
def test_forgives_other_spellings(text: str) -> None:
    assert write_problem(parse_problem(text)) == EXAMPLE


def test_writing_and_reading_back_loses_nothing() -> None:
    rng = random.Random(1)
    for n in range(500):
        problem = random_problem(rng)
        if n % 3 == 0:
            problem = replace(problem, g=10.0, after=After(rng.choice([0.5, 3.0]), "s"))
        assert parse_problem(write_problem(problem)) == problem


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("", "Type a problem"),
        ("banana", "is not a block"),
        ("5 kg", "Say where the block is"),
        ("5 kg on slope", "Give the slope its angle"),
        ("5 kg on slope 95°", "between 0° and 90°"),
        ("5 kg on rough floor", "friction"),
        ("5 kg hanging, μ = 0.2", "no friction"),
        ("5 kg on floor, μs = 0.1, μk = 0.3", "μk cannot be more"),
        ("5 kg hanging, F = 5 N", "up or down"),
        ("5 kg on floor, F = 5 N sideways", "not a direction"),
        ("5 kg on floor, F = 5 lb", "not a force this app reads"),
        ("0 kg on floor", "more than 0"),
        ("3 kg on floor — 4 kg on floor", "how the blocks are joined"),
        ("3 kg on floor — rope — 4 kg hanging", "change direction"),
        ("3 kg on floor — rope over pulley — 4 kg on floor", "no pulley"),
        ("3 kg on floor — spring 5 N/m — 4 kg on floor", "only join a block to a wall"),
        ("3 kg on floor — rope", "leads nowhere"),
        ("wall — rope — 3 kg on floor — rope — wall", "Only one end"),
        ("spring — 3 kg hanging", "stiffness"),
        ("wall — rope — 3 kg on floor, v = 2 m/s", "cannot be moving"),
        ("wall — spring 5 N/m — 3 kg on floor, v = 2 m/s", "how far the spring"),
        ("A = 3 kg on floor — rope — A = 3 kg on floor", "same name"),
        (" — ".join(["1 kg on floor"] + ["rope — 1 kg on floor"] * 6), "is the most"),
    ],
)
def test_says_what_is_wrong(text: str, message: str) -> None:
    with pytest.raises(ProblemError, match=message):
        parse_problem(text)


def test_a_push_points_into_the_surface_and_a_pull_away_from_it() -> None:
    assert parse_problem("5 kg on floor, push 20 N at 30°").blocks[0].forces[0].angle == -30
    assert parse_problem("5 kg on floor, pull 20 N at 30°").blocks[0].forces[0].angle == 30


def test_settings_can_stand_anywhere() -> None:
    problem = parse_problem("5 kg on floor, g = 10 — rope — 2 kg on floor, F = 3 N; after 2 m")
    assert problem.g == 10
    assert problem.after == After(2, "m")


@pytest.mark.parametrize(
    ("typed", "read", "says"),
    [
        (
            "5 kg on slope 30°, — rope over pulley — 3 kg hanging, mu is 0.3",
            "5 kg on slope 30°, μ = 0.3 — rope over pulley — 3 kg hanging",
            "The friction, μ = 0.3, was put on A, the only block it can belong to.",
        ),
        (
            "5 kg on slope 30, rope over pulley, 3 kg hanging, mu 0.3",
            "5 kg on slope 30°, μ = 0.3 — rope over pulley — 3 kg hanging",
            "was put on A",
        ),
        (
            "m on slope θ, rope over pulley, 2m hanging, μ = μ",
            "m on slope θ, μ = μ — rope over pulley — 2m hanging",
            "was put on A",
        ),
        (
            "3 kg hanging — rope over pulley — 5 kg box on floor; μs = 0.3, μk = 0.2",
            "3 kg hanging — rope over pulley — 5 kg on floor, μs = 0.3, μk = 0.2",
            "",
        ),
        (
            "2 kg on floor — rope — 3 kg on floor, F = 20 N right; μ = 0.2",
            "2 kg on floor, μ = 0.2 — rope — 3 kg on floor, μ = 0.2, F = 20 N right",
            "was put on A and B, the blocks on a surface.",
        ),
        (
            "2 kg on floor — rope — 3 kg on floor, F = 20 N right; μs = 0.3, μk = 0.2",
            "2 kg on floor, μs = 0.3, μk = 0.2 — rope — 3 kg on floor, μs = 0.3, μk = 0.2, F = 20 N right",
            "was put on A and B",
        ),
        (
            "wall, spring k = 200 N/m, stretched 10 cm, 2 kg on floor",
            "wall — spring k = 200 N/m, stretched 10 cm — 2 kg on floor",
            "",
        ),
    ],
)
def test_friction_finds_its_block_and_commas_may_stand_for_dashes(
    typed: str, read: str, says: str
) -> None:
    case, notes = parse_with_notes(typed)
    assert write(case) == read
    assert says in " ".join(notes)


@pytest.mark.parametrize(
    ("typed", "says"),
    [
        (
            "2 kg on floor — rope — 3 kg on floor — rope over pulley — 4 kg hanging, μ = 0.2",
            "several lie on a surface",
        ),
        ("2 kg hanging — rope over pulley — 4 kg hanging, μ = 0.2", "Block B hangs in the air"),
        (
            "2 kg on smooth floor — rope over pulley — 4 kg hanging, μ = 0.2",
            "Block B hangs in the air",
        ),
    ],
)
def test_friction_that_fits_no_block_or_several_is_refused(typed: str, says: str) -> None:
    with pytest.raises(ProblemError, match=says):
        parse_with_notes(typed)
