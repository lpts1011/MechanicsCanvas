from __future__ import annotations

import random

import pytest
from problems import random_problem

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.solver.forces import analyse
from mechanicscanvas.study.goal import (
    Change,
    Wanted,
    changes,
    find_value,
    measure,
    rest_ranges,
    with_value,
)
from mechanicscanvas.study.notation import EXAMPLE, parse_problem
from mechanicscanvas.study.worked import solve_by_hand


def text_of(problem_text: str) -> str:
    solution = solve_by_hand(parse_problem(problem_text))
    return "\n".join([solution.headline, *(x for s in solution.steps for x in (s.title, *s.lines))])


def test_the_example_is_decided_before_f_equals_ma() -> None:
    text = text_of(EXAMPLE)
    assert text.startswith("Everything stays at rest")
    for part in ("4.9 N", "8.487 N", "down the slope", "29.4 N", "Common mistake"):
        assert part in text
    assert "Use F = ma" not in text


def test_moving_blocks_get_newtons_second_law() -> None:
    text = text_of("5 kg on slope 30°, μ = 0.2 — rope over pulley — 5 kg hanging")
    assert "24.5 N > 8.487 N" in text
    assert "a = 16.01 N / 10 kg = 1.601 m/s²" in text
    assert "T = 40.99 N" in text


def test_slack_rope_is_explained() -> None:
    text = text_of("2 kg on slope 30°, μ = 0.3 — rope — 2 kg on slope 30°")
    assert "T = −2.546 N" in text
    assert "goes slack" in text


def test_after_a_time_and_a_distance() -> None:
    assert "v = a·t = 2 m/s² × 3 s = 6 m/s" in text_of("2 kg on floor, F = 4 N; after 3 s")
    assert "so the speed is 6 m/s" in text_of("2 kg on floor, F = 4 N; after 9 m")
    assert "never gets that far" in text_of("2 kg on floor, μ = 0.5, v = 2 m/s; after 9 m")


def test_every_random_problem_can_be_told() -> None:
    rng = random.Random(21)
    for _ in range(400):
        problem = random_problem(rng)
        try:
            solution = solve_by_hand(problem)
        except ProblemError as error:
            assert "lifts" in str(error)
            continue
        assert solution.headline
        for step in solution.steps:
            assert step.title and step.lines
            for line in step.lines:
                assert "nan" not in line and "inf" not in line and "--" not in line
                assert "= -" not in line, "minus signs are proper ones"


def test_the_masses_that_keep_the_example_still() -> None:
    found = rest_ranges(parse_problem(EXAMPLE), Change("mass", 1))
    assert len(found) == 1
    assert found[0].low == pytest.approx(5 * (0.5 - 0.2 * 0.8660254))
    assert found[0].high == pytest.approx(5 * (0.5 + 0.2 * 0.8660254))


def test_the_least_friction_that_holds() -> None:
    found = rest_ranges(parse_problem("2 kg on slope 30°, μ = 0.1"), Change("friction", 0))
    assert found[0].low == pytest.approx(0.5773503)
    assert found[0].high is None


def test_a_wanted_acceleration_can_have_two_answers() -> None:
    problem = parse_problem(EXAMPLE)
    answer = find_value(problem, Change("mass", 1), Wanted("acceleration"), 1.0)
    assert len(answer.values) == 2
    for value in answer.values:
        result = analyse(with_value(problem, Change("mass", 1), value))
        assert measure(result, Wanted("acceleration")) == pytest.approx(1.0)


def test_an_unreachable_target_says_what_is_possible() -> None:
    answer = find_value(parse_problem(EXAMPLE), Change("mass", 1), Wanted("acceleration"), 20.0)
    assert answer.values == ()
    assert answer.reachable is not None
    assert answer.reachable[1] == pytest.approx(9.8, abs=0.01)


def test_a_jump_past_the_target_is_not_an_answer() -> None:
    # It starts to slide at 0.29 × g or not at all, never at 0.1 m/s².
    problem = parse_problem("1 kg on floor, μs = 0.5, μk = 0.2, F = 3 N")
    answer = find_value(problem, Change("force", 0, 0), Wanted("acceleration"), 0.1)
    assert answer.values == ()


def test_one_slope_has_one_angle() -> None:
    problem = parse_problem("1 kg on slope 20° — rope — 2 kg on slope 20°")
    assert [c.kind for c in changes(problem)].count("angle") == 1
    assert {b.angle for b in with_value(problem, Change("angle", 0), 40.0).blocks} == {40.0}
