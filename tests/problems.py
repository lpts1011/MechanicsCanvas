"""Random problems shared by several tests."""

from __future__ import annotations

import random

from mechanicscanvas.domain.problem import Block, Force, Place, Problem, ProblemError, Tie, check


def random_problem(rng: random.Random, *, ties: bool = True) -> Problem:
    """A valid problem of any supported shape."""
    while True:
        count = rng.randint(1, 4)
        shape = rng.choice(["row", "one pulley", "two pulleys"])
        pulleys = [False] * (count - 1)
        if shape != "row" and count > 1:
            pulleys[rng.randrange(count - 1)] = True
        if shape == "two pulleys" and count > 2:
            pulleys[0] = pulleys[-1] = True
        blocks: list[Block] = []
        place, angle = Place.FLOOR, 0.0
        for index in range(count):
            if index == 0 or pulleys[index - 1]:
                place = rng.choice(list(Place))
                angle = float(rng.randint(5, 80)) if place is Place.SLOPE else 0.0
            static = 0.0 if place is Place.HANGING else rng.choice([0.0, 0.1, 0.3, 0.6, 0.9])
            kinetic = round(static * rng.choice([1.0, 1.0, 0.7]), 3)
            forces = []
            if rng.random() < 0.4:
                size = float(rng.randint(1, 40))
                if place is Place.HANGING:
                    forces.append(Force(size, rng.choice(["up", "down"])))
                elif place is Place.SLOPE:
                    way = rng.choice(["up", "down", "horizontal"])
                    tilt = 0.0 if way == "horizontal" else rng.choice([0.0, 20.0, -20.0])
                    forces.append(Force(size, way, tilt))
                else:
                    forces.append(
                        Force(size, rng.choice(["right", "left"]), rng.choice([0.0, 30.0, -30.0]))
                    )
            blocks.append(
                Block(
                    "ABCD"[index],
                    float(rng.randint(1, 12)),
                    place,
                    angle,
                    static,
                    kinetic,
                    tuple(forces),
                )
            )
        start = end = None
        if ties and rng.random() < 0.4:
            tie = rng.choice([Tie(), Tie(200.0), Tie(150.0, 0.1), Tie(150.0, -0.05)])
            start, end = (tie, None) if rng.random() < 0.5 else (None, tie)
        try:
            return check(
                Problem(
                    tuple(blocks), tuple("pulley" if p else "rope" for p in pulleys), start, end
                )
            )
        except ProblemError:
            continue
