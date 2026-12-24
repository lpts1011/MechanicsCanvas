from __future__ import annotations

import random
from dataclasses import replace

import pytest
from problems import random_problem

from mechanicscanvas.domain.edit import add_block, change_block, move_block, remove_block, set_tie
from mechanicscanvas.domain.problem import Place, ProblemError, Tie, check
from mechanicscanvas.study.notation import parse_problem, write_problem


def test_a_hanging_block_brings_its_pulley() -> None:
    problem, index = add_block(parse_problem("5 kg on slope 30°"), Place.HANGING)
    assert write_problem(problem) == "5 kg on slope 30° — rope over pulley — 2 kg hanging"
    assert index == 1


def test_blocks_alike_share_a_plain_rope() -> None:
    problem, _ = add_block(parse_problem("5 kg on floor"), Place.FLOOR)
    assert problem.pulleys == (False,)
    problem, _ = add_block(parse_problem("5 kg on slope 25°"), Place.SLOPE)
    assert problem.blocks[1].angle == 25


def test_a_table_gets_a_second_hanging_block_at_its_other_end() -> None:
    problem, index = add_block(
        parse_problem(
            "3 kg on floor — rope over pulley — 5 kg hanging, F = 1 N down — rope — 1 kg hanging"
        ),
        Place.HANGING,
    )
    assert sum(problem.pulleys) in (1, 2)
    assert check(problem)
    assert index in (0, 3)


@pytest.mark.parametrize(
    ("text", "place", "index"),
    [
        ("2 kg on floor, F = 10 N right", Place.FLOOR, 0),
        ("2 kg on floor, F = 10 N left", Place.FLOOR, 1),
        ("2 kg on floor, F = 10 N right", Place.HANGING, 0),
        ("2 kg on slope 30°, F = 30 N up", Place.SLOPE, 0),
        ("2 kg on slope 30°, F = 30 N horizontal", Place.SLOPE, 0),
        # The other end is taken, or there is no pull.
        ("wall — rope — 2 kg on floor, F = 10 N right", Place.FLOOR, 1),
        ("2 kg on floor, F = 10 N up", Place.FLOOR, 1),
    ],
)
def test_a_new_block_goes_behind_the_pull(text: str, place: Place, index: int) -> None:
    assert add_block(parse_problem(text), place)[1] == index


def test_a_seventh_block_is_refused_for_the_right_reason() -> None:
    problem = parse_problem("2 kg on floor, F = 10 N right")
    for _ in range(5):
        problem, _ = add_block(problem, Place.FLOOR)
    with pytest.raises(ProblemError, match="6 blocks is the most"):
        add_block(problem, Place.FLOOR)


def test_removing_the_middle_joins_its_neighbours() -> None:
    problem = parse_problem(
        "3 kg hanging — rope over pulley — 4 kg on floor — rope over pulley — 5 kg hanging"
    )
    assert write_problem(remove_block(problem, 1)) == (
        "3 kg hanging — rope over pulley — C = 5 kg hanging"
    )
    with pytest.raises(ProblemError, match="at least one"):
        remove_block(parse_problem("3 kg hanging"), 0)


def test_moving_a_block_repairs_the_rope() -> None:
    problem = parse_problem("3 kg on floor, μ = 0.2 — rope — 4 kg on floor, μ = 0.2, F = 5 N")
    moved = move_block(problem, 1, Place.HANGING)
    assert moved.pulleys == (True,)
    assert moved.blocks[1].static == 0
    assert moved.blocks[1].forces == ()


def test_one_slope_keeps_one_angle() -> None:
    problem = parse_problem("1 kg on slope 20° — rope — 2 kg on slope 20°")
    changed = change_block(problem, 1, replace(problem.blocks[1], angle=35.0))
    assert [block.angle for block in changed.blocks] == [35.0, 35.0]


def test_ties_go_to_the_chosen_end() -> None:
    problem = parse_problem("1 kg on floor — rope — 2 kg on floor")
    assert set_tie(problem, 1, Tie()).end == Tie()
    assert set_tie(problem, 0, Tie()).start == Tie()
    assert set_tie(set_tie(problem, 0, Tie()), 0, None).tie is None


def test_any_random_editing_leaves_a_valid_problem() -> None:
    rng = random.Random(13)
    for _ in range(60):
        problem = random_problem(rng)
        for _ in range(12):
            index = rng.randrange(len(problem.blocks))
            try:
                what = rng.randrange(4)
                if what == 0:
                    problem, _ = add_block(problem, rng.choice(list(Place)))
                elif what == 1:
                    problem = remove_block(problem, index)
                elif what == 2:
                    problem = move_block(problem, index, rng.choice(list(Place)))
                else:
                    problem = set_tie(problem, index, rng.choice([None, Tie(), Tie(100.0, 0.1)]))
            except ProblemError as error:
                assert str(error)
            assert parse_problem(write_problem(check(problem))) == problem
