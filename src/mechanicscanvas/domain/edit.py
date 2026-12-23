"""Changing a problem one piece at a time, keeping it one that can be solved.

Adding or moving a block often means a rope must now go over a pulley, or need not any
more. These functions work that out, so nobody has to repair the row by hand.
"""

from __future__ import annotations

from dataclasses import replace
from itertools import product

from .problem import Block, Force, Place, Problem, ProblemError, Tie, check, group, names

NEW_MASS = 2.0
NEW_ANGLE = 30.0


def _fits(problem: Problem) -> Problem | None:
    try:
        return check(problem)
    except ProblemError:
        return None


def _with_pulleys(problem: Problem, wished: tuple[bool, ...]) -> Problem:
    """The problem with pulleys where they are needed, as close to ``wished`` as possible."""
    choices = sorted(
        product((False, True), repeat=len(wished)),
        key=lambda pulleys: sum(a != b for a, b in zip(pulleys, wished, strict=True)),
    )
    for pulleys in choices:
        fitted = _fits(replace(problem, pulleys=pulleys))
        if fitted is not None:
            return fitted
    return check(replace(problem, pulleys=wished))  # raises, and says what is wrong


def _spare_name(problem: Problem) -> str:
    taken = {block.name for block in problem.blocks}
    return next(name for name in names() if name not in taken)


def add_block(problem: Problem, place: Place) -> tuple[Problem, int]:
    """Join a new block to the row, where it fits. Returns the problem and the block's index."""
    angle = 0.0
    if place is Place.SLOPE:
        slopes = [block.angle for block in problem.blocks if block.place is Place.SLOPE]
        angle = slopes[-1] if slopes else NEW_ANGLE
    block = Block(_spare_name(problem), NEW_MASS, place, angle)
    blocks, count = problem.blocks, len(problem.blocks)
    # Something hanging next to a table or a slope goes over its edge; two alike share a rope.
    over_first = (True, False) if place is Place.HANGING else (False, True)
    for pulley in over_first:
        if problem.end is None:
            made = _fits(
                replace(problem, blocks=(*blocks, block), pulleys=(*problem.pulleys, pulley))
            )
            if made is not None:
                return made, count
        if problem.start is None:
            made = _fits(
                replace(problem, blocks=(block, *blocks), pulleys=(pulley, *problem.pulleys))
            )
            if made is not None:
                return made, 0
    where = {
        Place.FLOOR: "on the floor",
        Place.SLOPE: "on a slope",
        Place.HANGING: "that hangs",
    }[place]
    raise ProblemError(
        f"There is no end of the row where another block {where} fits. Remove a block or the "
        "wall first, or start a new problem."
    )


def remove_block(problem: Problem, index: int) -> Problem:
    if len(problem.blocks) == 1:
        raise ProblemError("A problem needs at least one block.")
    blocks = (*problem.blocks[:index], *problem.blocks[index + 1 :])
    pulleys = list(problem.pulleys)
    if index == 0:
        pulleys.pop(0)
    elif index == len(problem.blocks) - 1:
        pulleys.pop()
    else:
        after = pulleys.pop(index)
        pulleys[index - 1] = pulleys[index - 1] or after
    return _with_pulleys(replace(problem, blocks=blocks, pulleys=tuple(pulleys)), tuple(pulleys))


def _replace_block(problem: Problem, index: int, block: Block) -> tuple[Block, ...]:
    return (*problem.blocks[:index], block, *problem.blocks[index + 1 :])


def change_block(problem: Problem, index: int, block: Block) -> Problem:
    """Put ``block`` in place of the one at ``index``."""
    old = problem.blocks[index]
    blocks = _replace_block(problem, index, block)
    if block.speed != old.speed or block.heading != old.heading:
        # Ropes give the row one speed, so the newest one counts.
        blocks = tuple(
            other if n == index else replace(other, speed=0.0, heading="")
            for n, other in enumerate(blocks)
        )
    if block.place is old.place and block.angle != old.angle:
        # Blocks joined on the same slope stay on one slope.
        blocks = tuple(
            replace(other, angle=block.angle)
            if other.place is Place.SLOPE and group(problem, n) == group(problem, index)
            else other
            for n, other in enumerate(blocks)
        )
    changed = replace(problem, blocks=blocks)
    if block.place is old.place:
        return check(changed)
    return _with_pulleys(changed, problem.pulleys)


def move_block(problem: Problem, index: int, place: Place, angle: float = NEW_ANGLE) -> Problem:
    """Put a block somewhere else. Forces and speeds that make no sense there are dropped."""
    block = problem.blocks[index]
    forces = tuple(
        Force(force.size, "right" if place is Place.FLOOR else "up")
        for force in block.forces
        if place is not Place.HANGING
    )
    moved = Block(
        block.name,
        block.mass,
        place,
        angle if place is Place.SLOPE else 0.0,
        0.0 if place is Place.HANGING else block.static,
        0.0 if place is Place.HANGING else block.kinetic,
        forces,
    )
    return change_block(problem, index, moved)


def set_tie(problem: Problem, index: int, tie: Tie | None) -> Problem:
    """Tie the end nearest to block ``index`` to a wall, or (with None) untie it."""
    if tie is None:
        return check(replace(problem, start=None, end=None))
    at_end = problem.end is not None or (
        problem.start is None and index == len(problem.blocks) - 1 and index > 0
    )
    blocks = problem.blocks
    if not tie.is_spring:
        blocks = tuple(replace(block, speed=0.0, heading="") for block in blocks)
    return check(
        replace(
            problem,
            blocks=blocks,
            start=None if at_end else tie,
            end=tie if at_end else None,
        )
    )
