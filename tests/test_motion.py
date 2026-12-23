from __future__ import annotations

import math
import random

import pytest
from problems import random_problem

from mechanicscanvas.domain.problem import ProblemError
from mechanicscanvas.solver.motion import simulate
from mechanicscanvas.study.notation import parse_problem


def motion(text: str):
    return simulate(parse_problem(text))


def test_up_the_slope_and_back_down() -> None:
    result = motion("2 kg on slope 30°, μ = 0.2, v = 4 m/s up; after 1 s")
    up = 9.8 * (0.5 + 0.2 * math.cos(math.radians(30)))
    down = 9.8 * (0.5 - 0.2 * math.cos(math.radians(30)))
    top = 4 / up
    assert result.stages[1].start == pytest.approx(top)
    later = result.at(1.0)
    assert later.velocity[0] == pytest.approx(-down * (1 - top))
    assert later.position[0] == pytest.approx(4 * top / 2 - down * (1 - top) ** 2 / 2)


def test_up_the_slope_and_staying_there() -> None:
    result = motion("2 kg on slope 30°, μs = 0.8, μk = 0.6, v = 4 m/s up")
    assert result.comes_to_rest == pytest.approx(result.stages[1].start)
    assert result.at(100.0).velocity == (0.0,)


def test_smooth_spring_swings_for_ever() -> None:
    result = motion("wall — spring k = 200 N/m, stretched 10 cm — 2 kg on floor")
    period = 2 * math.pi * math.sqrt(2 / 200)
    assert result.at(period / 2).position[0] == pytest.approx(-0.2)
    assert result.at(period).position[0] == pytest.approx(0.0, abs=1e-9)
    assert result.at(period / 4).velocity[0] == pytest.approx(-1.0)


def test_friction_takes_the_same_bite_from_every_half_swing() -> None:
    result = motion("wall — spring k = 200 N/m, stretched 10 cm — 2 kg on floor, μ = 0.1")
    ends = [0.1 + stage.lines[0].position for stage in result.stages]
    assert ends == pytest.approx([0.1, -0.0804, 0.0608, -0.0412, 0.0216, -0.002])
    assert result.comes_to_rest is not None


def test_a_rope_goes_slack_part_way_through_a_swing() -> None:
    result = motion(
        "wall — spring k = 400 N/m, stretched 20 cm — 1 kg on floor — rope — 1 kg on floor"
    )
    # Pulled together until the spring is slack; then the front block coasts on into the rear one.
    first, second = result.stages[:2]
    assert first.analysis.outcome.tight[1]
    assert not second.analysis.outcome.tight[1]
    assert 0.2 + first.lines[0].at(first.end)[0] == pytest.approx(0.0, abs=1e-6)


def test_a_slack_rope_that_pulls_tight_ends_the_story() -> None:
    result = motion("2 kg on floor, μ = 0.5, v = 3 m/s right — rope — 2 kg on floor, μ = 0.1")
    assert result.stages[0].analysis.outcome.tight[1]
    result = motion("2 kg on floor, μ = 0.1, v = 3 m/s right — rope — 2 kg on floor, μ = 0.5")
    assert not result.stages[0].analysis.outcome.tight[1]
    assert not result.ending
    assert result.comes_to_rest == pytest.approx(3 / 0.98)


def test_after_a_distance() -> None:
    result = motion("2 kg on floor, F = 4 N; after 9 m")
    assert result.duration == pytest.approx(3.0)
    assert motion("2 kg on floor, μ = 0.5, v = 2 m/s; after 9 m").when_travelled(9) is None


def _step_by_step(result, end: float, steps: int = 20_000) -> tuple[list[float], list[float]]:
    """Plain small steps in time, using only the accelerations."""
    x, v = [0.0] * len(result.problem.blocks), list(result.at(0.0).velocity)
    dt = end / steps
    for n in range(steps):
        a = result.at((n + 0.5) * dt).acceleration
        for i, value in enumerate(a):
            x[i] += v[i] * dt + value * dt * dt / 2
            v[i] += value * dt
    return x, v


def test_positions_and_speeds_match_the_accelerations() -> None:
    rng = random.Random(3)
    moved = 0
    while moved < 12:
        problem = random_problem(rng)
        try:
            result = simulate(problem)
        except ProblemError:
            continue
        if not result.moves:
            continue
        moved += 1
        end = result.duration
        x, v = _step_by_step(result, end, 4000)
        size = 1 + max(abs(value) for value in result.at(end).position)
        assert result.at(end).position == pytest.approx(x, abs=2e-3 * size)
        assert result.at(end).velocity == pytest.approx(v, abs=5e-3 * size)


def test_ropes_never_stretch_and_time_never_stalls() -> None:
    rng = random.Random(5)
    for _ in range(400):
        problem = random_problem(rng)
        try:
            result = simulate(problem)
        except ProblemError as error:
            assert "lifts" in str(error)
            continue
        assert 0 < result.duration < 1e5
        for stage in result.stages:
            assert stage.end > stage.start
        for n in range(21):
            moment = result.at(result.duration * n / 20)
            for one, two in zip(moment.position, moment.position[1:], strict=False):
                assert two - one <= 1e-6
