from __future__ import annotations

import random
from dataclasses import replace

import pytest
from problems import random_problem

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.solver.chain import ROPE, Chain, solve
from mechanicscanvas.solver.forces import analyse
from mechanicscanvas.study.notation import parse_problem


def forces(text: str):
    return analyse(parse_problem(text))


def accelerations_by_impulses(chain: Chain) -> list[float]:
    """The same physics by a completely different method.

    From rest, the speeds after one short moment minimise a convex energy (Gauss's principle
    with friction). Friction and rope pulls are its multipliers: improve them one at a time,
    each kept inside its own limits, until nothing changes.
    """
    count = chain.count
    rub, pull = [0.0] * count, [0.0] * (count + 1)

    def a(i: int) -> float:
        return (chain.drive[i] + rub[i] + pull[i + 1] - pull[i]) / chain.mass[i]

    for _ in range(200_000):
        change = 0.0
        for i in range(count):
            new = min(max(rub[i] - chain.mass[i] * a(i), -chain.grip[i]), chain.grip[i])
            change, rub[i] = max(change, abs(new - rub[i])), new
        for link in range(count + 1):
            if chain.tie(link) != ROPE:
                continue
            ahead = a(link) if link < count else 0.0
            behind = a(link - 1) if link else 0.0
            give = (1 / chain.mass[link] if link < count else 0.0) + (
                1 / chain.mass[link - 1] if link else 0.0
            )
            new = max(0.0, pull[link] + (ahead - behind) / give)
            change, pull[link] = max(change, abs(new - pull[link])), new
        if change < 1e-12:
            break
    return [a(i) for i in range(count)]


def test_agrees_with_an_independent_method_on_random_problems() -> None:
    rng = random.Random(7)
    seen = {"rest": 0, "move": 0, "slack": 0}
    for _ in range(400):
        problem = random_problem(rng)
        if problem.tie is not None and problem.tie.is_spring and problem.tie.stretch is None:
            continue
        # With one friction coefficient the energy has a single lowest point.
        problem = replace(
            problem, blocks=tuple(replace(b, kinetic=b.static) for b in problem.blocks)
        )
        try:
            result = analyse(problem)
        except ProblemError as problem_error:
            assert "lifts" in str(problem_error)
            continue
        expected = accelerations_by_impulses(result.chain)
        assert result.outcome.acceleration == pytest.approx(expected, abs=1e-6)
        seen["rest" if result.at_rest else "move"] += 1
        inner = result.outcome.tight[1:-1]
        seen["slack"] += not all(inner)
    assert min(seen.values()) > 20


def test_every_random_problem_has_an_answer_that_obeys_the_rules() -> None:
    """Static friction above sliding friction, springs of unknown length: always one answer."""
    rng = random.Random(11)
    solved = 0
    for _ in range(1500):
        problem = random_problem(rng)
        try:
            result = analyse(problem)  # adds up every free-body diagram itself
        except ProblemError as problem_error:
            assert "lifts" in str(problem_error)
            continue
        solved += 1
        chain, outcome = result.chain, result.outcome
        for i, (rub, way) in enumerate(zip(outcome.friction, outcome.direction, strict=True)):
            assert abs(rub) <= chain.grip[i] + 1e-6
            assert rub * way <= 1e-9
        for link, (low, high) in enumerate(outcome.tension_range):
            if chain.tie(link) == ROPE:
                assert low >= -1e-9
            assert low - 1e-6 <= outcome.tension[link] <= high + 1e-6
        for (low, high), rub in zip(outcome.friction_range, outcome.friction, strict=True):
            assert low - 1e-6 <= rub <= high + 1e-6
    assert solved > 1200


def test_the_block_that_a_plain_formula_gets_wrong() -> None:
    result = forces("5 kg on slope 30°, μ = 0.2 — rope over pulley — 3 kg hanging")
    assert result.at_rest
    assert result.outcome.tension[1] == pytest.approx(29.4)
    # 4.9 N of friction, down the slope, well inside the 8.49 N it could give.
    assert result.outcome.friction[0] == pytest.approx(-4.9)
    assert result.chain.grip[0] == pytest.approx(8.487, abs=1e-3)


@pytest.mark.parametrize(
    ("text", "acceleration", "tension"),
    [
        # Two hanging blocks: a = g (M − m) / (M + m), T = 2 M m g / (M + m).
        ("2 kg hanging — rope over pulley — 3 kg hanging", 1.96, 23.52),
        ("4 kg on floor — rope over pulley — 1 kg hanging", 1.96, 7.84),
        ("4 kg on floor, μ = 0.1 — rope over pulley — 1 kg hanging", 1.176, 8.624),
        ("2 kg on floor — rope — 3 kg on floor, F = 10 N", 2.0, 4.0),
        ("3 kg hanging — rope over pulley — 5 kg on slope 30", -0.6125, 27.5625),
    ],
)
def test_textbook_answers(text: str, acceleration: float, tension: float) -> None:
    result = forces(text)
    assert result.outcome.acceleration[0] == pytest.approx(acceleration)
    assert result.outcome.tension[1] == pytest.approx(tension)


def test_tilted_pull_lightens_the_block() -> None:
    result = forces("10 kg on floor, μ = 0.2, F = 50 N right at 30°")
    assert result.normal[0] == pytest.approx(73.0)
    assert result.outcome.acceleration[0] == pytest.approx((43.30127 - 14.6) / 10)


def test_horizontal_push_presses_a_block_onto_its_slope() -> None:
    result = forces("4 kg on slope 30°, F = 20 N horizontal")
    assert result.normal[0] == pytest.approx(39.2 * 0.8660254 + 10)
    assert result.outcome.acceleration[0] == pytest.approx((20 * 0.8660254 - 19.6) / 4)


def test_lifting_off_is_explained() -> None:
    with pytest.raises(ProblemError, match="lifts A off"):
        forces("1 kg on floor, F = 50 N right at 60°")


def test_a_rope_never_pushes() -> None:
    result = forces("2 kg on slope 30°, μ = 0.3 — rope — 2 kg on slope 30°")
    assert result.outcome.tight == (False, False, False)
    assert result.outcome.acceleration[1] == pytest.approx(-4.9)
    assert result.outcome.acceleration[0] == pytest.approx(-4.9 + 0.3 * 9.8 * 0.8660254)


def test_shared_grip_gives_a_range_not_a_guess() -> None:
    result = forces("2 kg on floor, μ = 0.5 — rope — 3 kg on floor, μ = 0.5, F = 5 N")
    assert result.at_rest
    assert result.outcome.tension_range[1] == pytest.approx((0.0, 9.8))


def test_hanging_spring_finds_its_stretch() -> None:
    result = forces("ceiling — spring k = 200 N/m — 3 kg hanging")
    assert result.stretch == pytest.approx(0.147)
    assert result.stretch_range is None


def test_friction_lets_a_spring_rest_at_many_lengths() -> None:
    result = forces("wall — spring k = 200 N/m — 2 kg on floor, μ = 0.1")
    assert result.stretch == pytest.approx(0.0)
    assert result.stretch_range == pytest.approx((-0.0098, 0.0098))


def test_exactly_at_the_limit_is_rest() -> None:
    assert forces("2 kg on floor, μ = 0.5, F = 9.8 N").at_rest
    assert not forces("2 kg on floor, μ = 0.5, F = 9.801 N").at_rest


def test_a_moving_block_feels_sliding_friction_even_when_it_could_rest() -> None:
    chain = Chain((2.0,), (0.0,), (9.0,), (5.0,))
    assert solve(chain).acceleration == (0.0,)
    assert solve(chain, (1,)).acceleration == (-2.5,)
